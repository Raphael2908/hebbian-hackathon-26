"""A grid in the arm's own millimetres, drawn on the top-down picture before GPT sees it.

GPT is poor at turning pixels into millimetres, and a flat picture has no scale of its own.
So we give it a ruler it can read: lines every 50 mm, labelled with the arm's own x and y.
GPT then reads a thing's place off the lines next to it.

The grid needs two marks on the bench whose place the arm knows, such as the two ends of a
ruler taped to the mat. Put them in `.env`, each as its pixel in the 1280 x 720 picture and
its x and y in mm:

    BENCH_MARKS="330,118=172,-184; 343,408=379,-175"

Two marks fix the scale, the turn and the shift, for a camera that looks straight down. The
grid is right at bench level only: a thing held up looks further from the picture's centre.
Without BENCH_MARKS nothing is drawn.

Look at the grid on a saved picture:

    uv run python -m projectx.camera.grid IN.jpg OUT.jpg
"""

from __future__ import annotations

import io
import os
import sys

SPACING_MM = 50
X_COLOUR, Y_COLOUR = (0, 255, 255), (255, 230, 0)  # cyan lines are x, yellow lines are y


def marks() -> list[tuple[complex, complex]] | None:
    """The marks from BENCH_MARKS, each as (pixel, mm), or None when there aren't two.

    A pixel is u + v j. A place in mm is y + x j, since y runs along the picture's u and x
    along its v: that way one complex number turns and scales pixels into mm.
    """
    pairs = []
    for part in os.environ.get("BENCH_MARKS", "").split(";"):
        try:
            pixel, place = part.split("=")
            u, v = (float(number) for number in pixel.split(","))
            x, y = (float(number) for number in place.split(","))
        except ValueError:
            continue
        pairs.append((complex(u, v), complex(y, x)))
    return pairs if len(pairs) >= 2 and pairs[0][0] != pairs[-1][0] else None


def _fit(pairs: list[tuple[complex, complex]]) -> tuple[complex, complex]:
    (pixel_a, place_a), (pixel_b, place_b) = pairs[0], pairs[-1]
    turn = (place_b - place_a) / (pixel_b - pixel_a)  # mm for each pixel, with the turn
    return turn, place_a - turn * pixel_a


def to_mm(u: float, v: float, pairs: list[tuple[complex, complex]]) -> tuple[float, float]:
    """The x and y in mm of the bench spot at pixel (u, v)."""
    turn, shift = _fit(pairs)
    place = turn * complex(u, v) + shift
    return place.imag, place.real


def to_pixel(x: float, y: float, pairs: list[tuple[complex, complex]]) -> tuple[float, float]:
    """The pixel of the bench spot at x, y in mm."""
    turn, shift = _fit(pairs)
    pixel = (complex(y, x) - shift) / turn
    return pixel.real, pixel.imag


def draw(jpeg: bytes) -> bytes | None:
    """The picture with the grid on it. None when there are no marks, or Pillow is missing."""
    pairs = marks()
    if not pairs or not jpeg:
        return None
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None  # run `uv sync`. GPT still gets the plain picture
    image = Image.open(io.BytesIO(jpeg)).convert("RGB")
    wide, high = image.size
    pen = ImageDraw.Draw(image)
    corners = [to_mm(u, v, pairs) for u in (0, wide) for v in (0, high)]
    low_x, high_x = min(c[0] for c in corners), max(c[0] for c in corners)
    low_y, high_y = min(c[1] for c in corners), max(c[1] for c in corners)

    def label(u: float, v: float, text: str, colour: tuple[int, int, int]) -> None:
        u, v = min(max(u, 2), wide - 46), min(max(v, 2), high - 18)
        box = pen.textbbox((u, v), text, font_size=15)
        pen.rectangle((box[0] - 2, box[1] - 1, box[2] + 2, box[3] + 1), fill=(0, 0, 0))
        pen.text((u, v), text, fill=colour, font_size=15)

    def ticks(low: float, high: float) -> range:
        return range(int(low // SPACING_MM) * SPACING_MM, int(high) + 1, SPACING_MM)

    for x in ticks(low_x, high_x):  # one x is a line across the picture
        (u0, v0), (u1, v1) = to_pixel(x, low_y, pairs), to_pixel(x, high_y, pairs)
        pen.line((u0, v0, u1, v1), fill=X_COLOUR, width=1)
        for u in (4, wide / 2, wide - 50):
            v = v0 + (v1 - v0) * (u - u0) / (u1 - u0)
            if 0 <= v < high:
                label(u, v - 9, f"x{x}", X_COLOUR)
    for y in ticks(low_y, high_y):  # one y is a line down the picture
        (u0, v0), (u1, v1) = to_pixel(low_x, y, pairs), to_pixel(high_x, y, pairs)
        pen.line((u0, v0, u1, v1), fill=Y_COLOUR, width=1)
        for v in (4, high / 2 - 40, high - 20):
            u = u0 + (u1 - u0) * (v - v0) / (v1 - v0)
            if 0 <= u < wide:
                label(u - 16, v, f"y{y}", Y_COLOUR)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=88)
    return out.getvalue()


if __name__ == "__main__":
    from hebbian_rua.client.environment import load_environment

    load_environment()
    drawn = draw(open(sys.argv[1], "rb").read())
    if not drawn:
        sys.exit('nothing drawn: set BENCH_MARKS="u,v=x,y; u,v=x,y" in .env, and run uv sync')
    open(sys.argv[2], "wb").write(drawn)
    print(f"wrote {sys.argv[2]}")
