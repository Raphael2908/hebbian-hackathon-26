"""CPU-only, local inference. Inputs are BGR arrays in the displayed coordinates."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from lighting import correct

ROOT = Path(os.environ.get("SOLDER_ASSETS", Path(__file__).resolve().parent))
LIMITS = json.loads((ROOT / "weights/thresholds.json").read_text())["per_class"]
NAMES = (
    "insufficient_solder",
    "excess_solder",
    "solder_bridge",
    "solder_void",
    "missing_component",
    "shifted_component",
    "burn",
    "physical_damage",
    "oxidation",
)
REASONS = {
    "solder_bridge": "Solder may be joining two adjacent pins.",
    "insufficient_solder": "There may be too little solder around the pin.",
    "excess_solder": "There may be too much solder on this pad.",
}


@dataclass(frozen=True)
class Hit:
    kind: str
    score: float | None
    box: tuple
    source: str = "YOLO"

    def overlap(self, other):
        l, t, r, b = self.box
        x, y, u, v = other.box
        intersection = max(0, min(r, u) - max(l, x)) * max(0, min(b, v) - max(t, y))
        return intersection / max(1, (r - l) * (b - t) + (u - x) * (v - y) - intersection)


def prepare(image, size=800):
    h, w = image.shape[:2]
    scale = size / max(w, h)
    width, height = round(w * scale), round(h * scale)
    x, y = (800 - width) // 2, (800 - height) // 2
    data = np.full((800, 800, 3), 114, np.uint8)
    mode = cv2.INTER_LINEAR if size == 800 else cv2.INTER_AREA
    data[y : y + height, x : x + width] = cv2.resize(image, (width, height), interpolation=mode)
    blob = np.ascontiguousarray(data[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32)
    return blob / 255.0, (x, y, scale)


class Detector:
    def __init__(self):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(ROOT / "weights/board.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def at_scale(self, image, size, *, support=False):
        blob, (x, y, scale) = prepare(image, size)
        h, w = image.shape[:2]
        rows = self.session.run(None, {"images": blob})[0][0]
        if rows.shape != (300, 6) or not np.isfinite(rows).all():
            raise ValueError("Invalid result. Check the model file.")
        hits = []
        for l, t, r, b, conf, idx in rows:
            kind = NAMES[int(idx)]
            minimum = 0.25 if support and kind == "solder_bridge" else LIMITS[kind]
            if conf < minimum:
                continue
            coords = np.clip((np.array([l, t, r, b]) - [x, y, x, y]) / scale, 0, [w, h, w, h])
            if coords[2] > coords[0] and coords[3] > coords[1]:
                hits.append(Hit(kind, float(conf), tuple(map(float, coords))))
        return hits

    def compact_views(self, image):
        """Pack three smaller views into one network call with gutters between them."""
        height, width = image.shape[:2]
        gray = cv2.cvtColor(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        data = np.full((800, 800, 3), 114, np.uint8)
        tiles = []
        for view, side, x, y in (
            (image, 192, 96, 96),
            (gray, 320, 448, 32),
            (image, 384, 208, 400),
        ):
            scale = side / max(height, width)
            w, h = max(1, round(scale * width)), max(1, round(scale * height))
            data[y : y + h, x : x + w] = cv2.resize(view, (w, h), interpolation=cv2.INTER_AREA)
            tiles.append((x, y, w, h, side))
        mapped = []
        for hit in self.at_scale(data, 800, support=True):
            l, t, r, b = hit.box
            for x, y, w, h, side in tiles:
                # Predictions spanning tiles or the padding do not describe a joint.
                if not (x <= (l + r) / 2 < x + w and y <= (t + b) / 2 < y + h):
                    continue
                if l < x - 4 or t < y - 4 or r > x + w + 4 or b > y + h + 4:
                    continue
                coords = (
                    max(l - x, 0) * width / w,
                    max(t - y, 0) * height / h,
                    min(r - x, w) * width / w,
                    min(b - y, h) * height / h,
                )
                mapped.append((Hit(hit.kind, hit.score, coords), side, min(r - l, b - t)))
                break
        kept = []
        for hit, side, short in mapped:
            if side == 384:
                if hit.score >= LIMITS[hit.kind]:
                    kept.append(hit)
                continue
            if hit.kind != "solder_bridge" or hit.score < 0.55:
                continue
            # Downsampling can merge two separate pads. For a small bridge in the
            # lowest-resolution view, require another view at the same position.
            if (
                side == 192
                and short < 20
                and not any(
                    s > side and h.kind == hit.kind and h.overlap(hit) >= 0.5 for h, s, _ in mapped
                )
            ):
                continue
            kept.append(hit)
        return kept

    def quarter_turn(self, image):
        # Horizontal and vertical bridges can score differently. Rotate the input
        # a quarter turn in memory, then map the box back to the displayed view.
        hits = []
        width = image.shape[1]
        for hit in self.at_scale(np.rot90(image), 800):
            l, t, r, b = hit.box
            hits.append(Hit(hit.kind, hit.score, (width - b, l, width - t, r)))
        return hits

    def predict(self, image, *, lighting="original"):
        # In testing even a single corrected view lost a labelled bridge.
        # Keep all detector inputs raw by default. The UI corrects its own copy.
        return self.combine(
            [
                self.at_scale(image, 800),
                self.compact_views(image),
                self.quarter_turn(correct(image, lighting)),
            ]
        )

    @staticmethod
    def combine(views):
        candidates = []
        for i, group in enumerate(views):
            for hit in group:
                if hit.kind not in REASONS:
                    continue
                if hit.kind != "solder_bridge" and hit.score < 0.55:
                    # Require another view before displaying a weak solder-volume warning.
                    if not any(
                        hit.kind == v.kind and hit.overlap(v) > 0.35
                        for j, other in enumerate(views)
                        if i != j
                        for v in other
                    ):
                        continue
                candidates.append(hit)
        hits = []
        for hit in sorted(candidates, key=lambda v: -v.score):
            if hit.kind in REASONS and not any(hit.overlap(h) > 0.35 for h in hits):
                hits.append(hit)
        return hits
