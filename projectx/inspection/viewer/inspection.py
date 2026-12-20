"""One local visual check. No audio, camera access or motion."""

from dataclasses import dataclass
from itertools import combinations

import numpy as np

from detector import REASONS, Detector
from framing import Shot, frame
from pin_gaps import gap_warnings


@dataclass
class Result:
    shot: Shot
    checked: int
    selected: int
    hits: list
    issue: str = ""

    @property
    def title(self):
        if self.issue:
            return "Retake photo"
        if not self.hits:
            return "No flags raised"
        return "Check " + ("this area" if len(self.hits) == 1 else f"these {len(self.hits)} areas")

    @property
    def reason(self):
        if self.issue:
            return self.issue
        if not self.hits:
            return "YOLO found no visible solder concern. Check the joints yourself."
        return " ".join(dict.fromkeys(REASONS[h.kind] for h in self.hits))


def close_views(a, b):
    if a.corners is None or b.corners is None:
        return False
    shift = np.linalg.norm(a.corners - b.corners, axis=1)
    return np.max(shift) <= 0.025 * min(a.pixels, b.pixels)


class Inspector:
    def __init__(self, on_view=None):
        self.model = Detector()
        self.on_view = on_view

    def example(self, image):
        """A public close-up is already cropped and has a different pin layout."""
        if self.on_view is not None:
            self.on_view(image)
        return Result(Shot(image), 1, 0, self.model.predict(image))

    def inspect_aligned(self, shot):
        if not shot.ready or shot.corners is None:
            raise ValueError("Expected an aligned photo of the demo board.")
        if self.on_view is not None:
            self.on_view(shot.image)
        hits = self.model.predict(shot.image)
        for warning in gap_warnings(shot.image):
            if not any(h.kind == warning.kind and h.overlap(warning) > 0.2 for h in hits):
                hits.append(warning)
        return hits

    def check(self, images, *, live=False):
        if not 1 <= len(images) <= 3:
            raise ValueError("Choose one to three photos.")
        shots = [frame(im) for im in images]
        good = sorted(
            (i for i, s in enumerate(shots) if s.ready),
            key=lambda i: (shots[i].matched, shots[i].focus),
            reverse=True,
        )
        if not good:
            i = max(range(len(shots)), key=lambda i: (shots[i].matched, shots[i].pixels))
            return Result(shots[i], 0, i, [], shots[i].problem)
        if not live:
            i = good[0]
            return Result(shots[i], 1, i, self.inspect_aligned(shots[i]))
        # Inspect two distinct steady views. Never merge unrelated stills.
        pair = next(
            (
                (i, j)
                for i, j in combinations(good, 2)
                if images[i].shape == images[j].shape
                and close_views(shots[i], shots[j])
                and not np.array_equal(images[i], images[j])
            ),
            None,
        )
        if not pair:
            return Result(
                shots[good[0]],
                0,
                good[0],
                [],
                "Need two clear, steady views. Hold still and check the lighting.",
            )
        i, j = pair
        first, second = (self.inspect_aligned(shots[k]) for k in (i, j))

        def agreed(a, b):
            return all(any(x.kind == y.kind and x.overlap(y) > 0.25 for y in b) for x in a)

        if not (agreed(first, second) and agreed(second, first)):
            return Result(shots[i], 2, i, [], "Views disagree. Recheck under even light.")
        return Result(shots[i], 2, i, first)
