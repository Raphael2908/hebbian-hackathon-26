"""Automatic lighting correction for the preview and offline comparison tests.

Reduce recoverable highlights, never synthesize detail in clipped regions.
The camera quality gate and all measurements use the original pixels.
"""

import cv2
import numpy as np

MODES = ("original", "glare", "contrast", "both")


def choose_mode(image):
    """Select one of the measured variants from the original 8-bit brightness."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # Use a histogram to ignore a few dark specks or bright pin tips.
    cumulative = np.cumsum(np.bincount(gray.ravel(), minlength=256))
    low, high = np.searchsorted(cumulative, [gray.size * 0.05, gray.size * 0.95])
    span = high - low
    glare = gray.size - cumulative[218] >= 0.005 * gray.size
    # Highlights can compress the midtones. Without them, leave all but the
    # flattest scenes alone. These heuristics were tuned on the development set.
    if glare:
        return "both" if span <= 110 else "glare"
    return "contrast" if span < 64 else "original"


def correct(image, mode="auto"):
    """Return a BGR image with identical geometry. Input is never modified."""
    if mode == "auto":
        mode = choose_mode(image)
    if mode not in MODES:
        raise ValueError("Unknown lighting mode")
    if mode == "original":
        return image
    y = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    luminance = y.astype(np.float32)
    if mode in ("contrast", "both"):
        # Contrast limited adaptive histogram equalization (CLAHE), with reduced
        # influence on very dark noise and nearly white reflections.
        enhanced = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(y)
        weight = np.minimum(np.clip(luminance / 40, 0, 1), np.clip((245 - luminance) / 55, 0, 1))
        delta = np.clip(enhanced.astype(np.float32) - luminance, -44, 44)
        luminance += 0.60 * weight * delta
    if mode in ("glare", "both"):
        # Soft shoulder over bright, near-neutral reflections. Preserve edges
        # and channel ratios. A broad white background alone is not a glint.
        light = y.astype(np.float32)
        radius = max(3, round(min(y.shape) * 0.045))
        mean = cv2.boxFilter(light, -1, (2 * radius + 1, 2 * radius + 1))
        saturation = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.float32)
        specular = np.clip((light - mean) / 55, 0, 1) * np.clip((150 - saturation) / 90, 0, 1)
        luminance -= 0.65 * np.maximum(light - 178, 0) * specular
    # Keep chroma stable, cap gain on dark areas. No sharpening or inpainting.
    gain = np.clip(luminance / np.maximum(y, 1), 0.70, 1.42)
    return np.clip(np.rint(image.astype(np.float32) * gain[:, :, None]), 0, 255).astype(np.uint8)
