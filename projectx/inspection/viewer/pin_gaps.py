"""Secondary check for a continuous silver path between adjacent pins on the demo PCB.

This is a geometry check. It never generates a model score or reads a test label.
"""

import cv2
import numpy as np

from detector import Hit
from framing import HEIGHT, PADS, WIDTH

# The regular grid has 8 horizontal rows and three pairs of closely spaced rows.
# Include the denser 8-pin header. Do not join diagonals or skip over pins.
PAIRS = [(PADS[i], PADS[i + 1]) for i in range(72) if i % 8 != 7]
PAIRS += [(PADS[i], PADS[i + 8]) for i in range(64) if i // 8 in (1, 3, 5)]


def spans_gap(hsv, a, b):
    """Test for a bright, low-saturation path flanked by visible board material."""
    x, y = a
    u, v = b
    if y == v:
        strip = hsv[y - 20 : y + 21, x : u + 1]
    elif x == u:
        strip = hsv[y : v + 1, x - 20 : x + 21].transpose(1, 0, 2)
    else:
        raise ValueError("Expected a horizontal or vertical pair.")
    h, s, value = cv2.split(strip)
    green = (h >= 34) & (h <= 102) & (s >= 62)
    metal = (~green) & (s < 110) & (value >= 46)
    mid = np.s_[:, 17:-17]
    if metal[mid].mean() < 0.10:
        return False
    # Reject a large colour cast, flat blown-out highlights, or an obscured gap.
    if min(green[mid][:6].mean(), green[mid][-6:].mean()) < 0.45:
        return False
    if np.mean(value[mid] > 248) > 0.12 or np.std(value[mid][metal[mid]]) < 14:
        return False
    # A path must connect both pad interiors and survive removal of hairline noise.
    path = cv2.morphologyEx(metal.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    path = cv2.erode(path, np.ones((3, 3), np.uint8))
    _, labels = cv2.connectedComponents(path, connectivity=8)
    start = set(labels[12:29, :10].ravel()) - {0}
    return bool(start.intersection(labels[12:29, -10:].ravel()))


def gap_warnings(aligned):
    if aligned.shape[:2] != (HEIGHT, WIDTH):
        raise ValueError("Align the board before checking its pin gaps.")
    hsv = cv2.cvtColor(aligned, cv2.COLOR_BGR2HSV)
    for a, b in PAIRS:
        if spans_gap(hsv, a, b):
            x, y = a
            u, v = b
            yield Hit("solder_bridge", None, (x - 17, y - 17, u + 17, v + 17), "pin gap")
