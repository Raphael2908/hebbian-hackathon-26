"""Find Bowen's board and score the shot before attempting a visual check."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

WIDTH, HEIGHT = 720, 810
TARGET = np.float32([[0, 0], [WIDTH - 1, 0], [WIDTH - 1, HEIGHT - 1], [0, HEIGHT - 1]])
# Pad centres measured in the overhead view (photo 3), normalized to the PCB edges.
PADS = [
    (x, y)
    for y in [36, 155, 205, 324, 374, 494, 544, 664]
    for x in [69, 154, 246, 332, 423, 509, 601, 686]
] + [(x, 786) for x in [192, 239, 287, 335, 382, 430, 478, 526]]


@dataclass
class Shot:
    image: np.ndarray
    problem: str = ""
    pixels: int = 0
    matched: int = 0
    focus: float = 0
    glare: float = 0
    corners: np.ndarray | None = None

    @property
    def ready(self):
        return not self.problem


def decode(source):
    if isinstance(source, (Path, str)):
        source = Path(source).read_bytes()
    im = cv2.imdecode(np.frombuffer(source, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise ValueError("Cannot open this image. Choose a JPEG or PNG.")
    return im


def fit_edges(hull, contour):
    # Estimate the corner under small reflections from the straight board edges.
    points = contour.reshape(-1, 2).astype(np.float32)
    lines = []
    for a, b in zip(hull, np.roll(hull, -1, axis=0)):
        u = b - a
        length = np.linalg.norm(u)
        d = (points - a) @ u / length**2
        normal = np.array([-u[1], u[0]]) / length
        near = points[(d > 0.12) & (d < 0.88) & (np.abs((points - a) @ normal) < 0.04 * length)]
        if len(near) < 20:
            return hull
        vx, vy, x, y = cv2.fitLine(near, cv2.DIST_HUBER, 0, 0.02, 0.02).ravel()
        lines.append([-vy, vx, vy * x - vx * y])
    corners = np.cross(np.roll(lines, 1, axis=0), np.array(lines))
    if np.any(abs(corners[:, 2]) < 0.5):
        return hull
    points = corners[:, :2] / corners[:, 2:]
    if np.max(np.linalg.norm(points - hull, axis=1)) > 0.12 * np.linalg.norm(hull[0] - hull[1]):
        return hull
    return points.astype(np.float32)


def measure(im, *, matched_ids=None):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    # A pin is typically less green than the substrate. This only measures layout.
    green = cv2.inRange(hsv, (33, 55, 25), (102, 255, 255))
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    matched, focus, glare = 0, [], []
    for index, (x, y) in enumerate(PADS):
        area = np.s_[y - 14 : y + 14, x - 14 : x + 14]
        if np.mean(green[area] == 0) > 0.23 and np.std(gray[area]) > 12:
            matched += 1
            if matched_ids is not None:
                matched_ids.append(index)
        focus.append(np.var(lap[area]))
        glare.append(np.mean(gray[area] > 246))
    return matched, float(np.median(focus)), float(np.percentile(glare, 95))


def frame(im):
    H, W = im.shape[:2]
    scale = min(1.0, 1800 / max(W, H))
    small = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    mask = cv2.inRange(cv2.cvtColor(small, cv2.COLOR_BGR2HSV), (35, 55, 28), (101, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    c = max(contours, key=cv2.contourArea, default=None)
    if c is None or cv2.contourArea(c) < 0.015 * mask.size:
        return Shot(im, "Find the green board. Fill most of the view with its solder side.")
    x, y, w, h = cv2.boundingRect(c)
    if min(x, y, mask.shape[1] - x - w, mask.shape[0] - y - h) < 4:
        return Shot(im, "Leave a little space around all four edges.")
    margin = round(0.055 * max(w, h))
    crop = im[
        max(0, int((y - margin) / scale)) : int((y + h + margin) / scale),
        max(0, int((x - margin) / scale)) : int((x + w + margin) / scale),
    ]
    hull = cv2.convexHull(c)
    pts = cv2.approxPolyDP(hull, 0.022 * cv2.arcLength(hull, True), True).reshape(-1, 2)
    if len(pts) != 4:
        return Shot(crop, "Show all four corners. Clear any obstruction or bright reflection.")
    pts = fit_edges(pts.astype(np.float32), c) / scale
    edges = np.roll(pts, -1, axis=0) - pts
    length = np.linalg.norm(edges, axis=1)
    px = int(length.min())
    if px < 120:
        return Shot(crop, "Zoom in. Aim for at least 500 pixels across the board.", px)
    unit = edges / length[:, None]
    skew = np.abs((unit * np.roll(unit, -1, axis=0)).sum(axis=1)).max()
    if (
        length.min() / length.max() < 0.69
        or skew > 0.26
        or (length / np.roll(length, 2)).max() > 1.22
    ):
        return Shot(crop, "View too oblique. Aim straight down, as in photo 3.", px)
    if px < 480:
        return Shot(crop, "Zoom in. Aim for at least 500 pixels across the board.", px)
    # Resolve orientation using the asymmetric header row, including mirrored feeds.
    best = None
    for flip in [False, True]:
        for turn in range(4):
            corners = np.roll(pts[::-1] if flip else pts, turn, axis=0).copy()
            matrix = cv2.getPerspectiveTransform(corners, TARGET)
            aligned = cv2.warpPerspective(im, matrix, (WIDTH, HEIGHT))
            hits, focus, glare = measure(aligned)
            if best is None or (hits, focus) > (best.matched, best.focus):
                best = Shot(aligned, "", px, hits, focus, glare, corners)
    if best.matched < 58:
        best.problem = "Cannot match the pin layout. Show the solder side and check focus."
    elif best.glare > 0.23 or (cv2.cvtColor(best.image, cv2.COLOR_BGR2GRAY) > 246).mean() > 0.025:
        best.problem = "Too much glare. Diffuse the light or change its angle."
    elif cv2.cvtColor(best.image, cv2.COLOR_BGR2GRAY).mean() < 48:
        best.problem = "Too dark. Use even lighting on the board."
    elif best.focus < 50:
        best.problem = "Refocus on the pins and keep the camera still."
    return best
