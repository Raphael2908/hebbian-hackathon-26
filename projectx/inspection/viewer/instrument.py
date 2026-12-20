"""Drawing primitives and image viewer for the local inspection window."""

import sys

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainterPath,
    QPen,
    QRadialGradient,
)

INK = "#1c1d21"
BASE = "#f3f4f6"
SURFACE = "#ffffff"
EDGE = "#dadce0"
DIM = "#686c74"
SUB = "#50545c"
WHITE = "#ffffff"
AC = "#006ade"
RED = "#d92732"
AMBER = "#a55706"
P = QPointF
R = QRectF
LEFT = Qt.AlignVCenter | Qt.AlignLeft
RIGHT = Qt.AlignVCenter | Qt.AlignRight
CENTER = Qt.AlignCenter


def color(c, alpha=255):
    q = QColor(c)
    q.setAlpha(round(max(0, min(255, alpha))))
    return q


def pen(c, width=1):
    return QPen(QColor(c), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def face(size=15, weight=500, mono=False, space=0):
    if sys.platform == "darwin":
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont if mono else QFontDatabase.GeneralFont)
    else:
        f = QFont("Consolas" if mono else "Segoe UI")
    f.setPixelSize(int(size))
    f.setWeight(QFont.Weight(weight))
    f.setLetterSpacing(QFont.AbsoluteSpacing, space)
    return f


def text(
    p, x, y, content, size=14, fg=WHITE, weight=500, width=500, align=LEFT, mono=False, space=0
):
    f = face(size, weight, mono, space)
    p.setFont(f)
    p.setPen(fg if isinstance(fg, QColor) else QColor(fg))
    line = QFontMetricsF(f).elidedText(str(content), Qt.ElideRight, max(1, int(width)))
    p.drawText(R(x, y - size * 1.1, width, size * 2.2), align, line)


def body(p, x, y, w, h, content, sz=15, fg=SUB):
    p.setPen(QColor(fg))
    p.setFont(face(sz, 400))
    p.drawText(R(x, y, w, h), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, content)


def tag(p, x, y, t, fg=DIM, width=320, align=LEFT):
    text(p, x, y, t, 12, fg, 600, width, align, True, 1.25)


def brush(c):
    return QBrush(c if isinstance(c, (QLinearGradient, QRadialGradient, QColor)) else QColor(c))


def box(p, r, fill, stroke=None, rad=10, lw=1):
    p.setBrush(brush(fill) if fill else Qt.NoBrush)
    p.setPen(pen(stroke, lw) if stroke else Qt.NoPen)
    p.drawRoundedRect(r, rad, rad)


def circle(p, x, y, r, fill, stroke=None, lw=1):
    p.setBrush(brush(fill) if fill else Qt.NoBrush)
    p.setPen(pen(stroke, lw) if stroke else Qt.NoPen)
    p.drawEllipse(P(x, y), r, r)


def line(p, x, y, u, v, stroke=EDGE, w=1):
    p.setPen(pen(stroke, w))
    p.drawLine(P(x, y), P(u, v))


def track(p, points, c, w=1.5):
    path = QPainterPath(P(*points[0]))
    for xy in points[1:]:
        path.lineTo(P(*xy))
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(c, w))
    p.drawPath(path)


def clip(p, r, rad=0):
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    p.setClipPath(path, Qt.IntersectClip)


def brackets(p, r, c=AC, length=15, lw=2):
    for x, sx in [(r.left(), 1), (r.right(), -1)]:
        for y, sy in [(r.top(), 1), (r.bottom(), -1)]:
            track(p, [(x + length * sx, y), (x, y), (x, y + length * sy)], c, lw)


def cross(p, x, y, c, length=5, gap=1, w=1):
    for sign in (-1, 1):
        line(p, x + sign * gap, y, x + sign * length, y, c, w)
        line(p, x, y + sign * gap, x, y + sign * length, c, w)


def icon(p, name, x, y, sz=20, c=WHITE):
    p.save()
    p.translate(x - sz / 2, y - sz / 2)
    p.scale(sz / 24, sz / 24)

    def l(a, b, u, v):
        line(p, a, b, u, v, c, 1.8)

    def t(*pts):
        track(p, pts, c, 1.8)

    def ring(a, b, r):
        circle(p, a, b, r, None, c, 1.8)

    def rect(a, b, w, h, r=2):
        box(p, R(a, b, w, h), None, c, r, 1.8)

    if name == "logo":
        brackets(p, R(2, 2, 20, 20), c, 5, 1.8)
        ring(12, 12, 6.5)
        circle(p, 12, 12, 2.8, c)
    elif name == "check":
        t((5, 12), (10, 17), (19, 7))
    elif name == "alert":
        t((12, 3), (22, 20), (2, 20), (12, 3))
        l(12, 9, 12, 13)
        circle(p, 12, 16.5, 1, c)
    elif name == "retake":
        t((3, 4), (3, 10), (9, 10))
        p.setPen(pen(c, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawArc(R(4, 4, 16, 16), 195 * 16, 325 * 16)
    elif name == "photo":
        rect(2.5, 4, 19, 16, 2.5)
        ring(8.5, 9.5, 1.7)
        t((4, 18), (9, 14), (12, 16), (17, 11), (21, 15))
    elif name == "camera":
        rect(2.5, 6, 19, 14, 2.4)
        ring(12, 13, 4)
        t((7, 6), (9, 3), (15, 3), (17, 6))
    elif name == "scan":
        brackets(p, R(3, 3, 18, 18), c, 5, 2)
        l(2, 12, 22, 12)
    elif name == "mic":
        rect(9, 2, 6, 13, 3)
        p.setPen(pen(c, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawArc(R(5, 4, 14, 14), 180 * 16, 180 * 16)
        l(12, 18, 12, 22)
        l(9, 22, 15, 22)
    elif name == "open":
        t((3, 15), (3, 20), (21, 20), (21, 15))
        t((7, 8), (12, 3), (17, 8))
        l(12, 4, 12, 15)
    elif name == "focus":
        ring(12, 12, 7.5)
        cross(p, 12, 12, c, 11, 5, 1.7)
        circle(p, 12, 12, 1.65, c)
    elif name == "expand":
        brackets(p, R(3, 3, 18, 18), c, 6, 1.9)
    elif name == "collapse":
        for a in (-1, 1):
            for b in (-1, 1):
                t((12 + a * 9, 12 + b * 3), (12 + a * 3, 12 + b * 3), (12 + a * 3, 12 + b * 9))
    elif name == "down":
        t((6, 9), (12, 15), (18, 9))
    elif name == "plus":
        l(5, 12, 19, 12)
        l(12, 5, 12, 19)
    elif name == "minus":
        l(5, 12, 19, 12)
    elif name == "zoom":
        ring(10, 10, 7)
        l(15, 15, 21, 21)
        cross(p, 10, 10, c, 3, 0, 1.6)
    elif name == "chip":
        rect(5, 5, 14, 14, 2)
        rect(9, 9, 6, 6, 1)
        for a in [8, 12, 16]:
            l(2, a, 5, a)
            l(19, a, 22, a)
            l(a, 2, a, 5)
            l(a, 19, a, 22)
    elif name == "layers":
        t((2, 7), (12, 2), (22, 7), (12, 12), (2, 7))
        t((2, 12), (12, 17), (22, 12))
        t((2, 17), (12, 22), (22, 17))
    elif name == "clock":
        ring(12, 12, 9)
        t((12, 6), (12, 12), (16, 14))
    elif name == "info":
        ring(12, 12, 9)
        circle(p, 12, 8, 1, c)
        l(12, 12, 12, 16)
    elif name == "show":
        ring(12, 12, 3)
        path = QPainterPath(P(1.5, 12))
        path.cubicTo(7, 3, 17, 3, 22.5, 12)
        path.cubicTo(17, 21, 7, 21, 1.5, 12)
        p.setPen(pen(c, 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    elif name == "folder":
        t((2, 18), (2, 6), (9, 6), (11, 8), (22, 8), (22, 18), (2, 18))
    elif name == "sparkles":
        t((10, 3), (12, 10), (18, 12), (12, 14), (10, 21), (8, 14), (2, 12), (8, 10), (10, 3))
        l(19, 2, 19, 8)
        l(16, 5, 22, 5)
    elif name == "pointer":
        t((4, 2), (19, 12), (12, 13), (8, 20), (4, 2))
    p.restore()


def as_image(a):
    im = np.ascontiguousarray(a)
    h, w = im.shape[:2]
    return QImage(im.data, w, h, im.strides[0], QImage.Format_BGR888).copy()


def cover(p, r, image, rad=6):
    s = max(r.width() / image.width(), r.height() / image.height())
    w, h = r.width() / s, r.height() / s
    p.save()
    clip(p, r, rad)
    p.drawImage(r, image, R((image.width() - w) / 2, (image.height() - h) / 2, w, h))
    p.restore()


def histogram(p, r, bins, accent):
    if bins is None:
        return
    # Counts from the original aligned image, square-root scaled so thin tails remain legible.
    peak = max(1, max(bins))
    dx = r.width() / len(bins)
    for i, count in enumerate(bins):
        height = max(1, r.height() * (count / peak) ** 0.5)
        k = i / len(bins)
        box(
            p,
            R(r.left() + dx * i, r.bottom() - height, max(1, dx - 1), height),
            color(accent, 95 + 155 * k),
            rad=0.7,
        )


def scope(p, r, pix, pt, zoom, accent):
    p.save()
    clip(p, r, 8)
    box(p, r, "#060d12", rad=0)
    cx, cy = r.center().x(), r.center().y()
    p.drawImage(
        R(cx - pt.x() * zoom, cy - pt.y() * zoom, pix.width() * zoom, pix.height() * zoom), pix
    )
    for k in (1, -1):
        for start, end in [(r.height() * 0.21, r.height() * 0.32)]:
            line(p, cx, cy + k * start, cx, cy + k * end, "#0b1a21", 3)
            line(p, cx, cy + k * start, cx, cy + k * end, accent, 1.3)
            line(p, cx + k * start, cy, cx + k * (r.height() * 0.32), cy, "#0b1a21", 3)
            line(p, cx + k * start, cy, cx + k * (r.height() * 0.32), cy, accent, 1.3)
    circle(p, cx, cy, r.height() * 0.21, None, color("#00151c", 200), 3)
    circle(p, cx, cy, r.height() * 0.21, None, accent, 1.3)
    p.restore()
    box(p, r, None, color(WHITE, 32), 8)


def callout(p, pt, title, accent, view, img, radius, locked, *, up=False, warning=False):
    """Keep the label outside the photo. Route the line between rows of pins."""
    x, y = pt.x(), pt.y()
    if min(img.left() - view.left(), view.right() - img.right()) < 144:
        return R()
    direction = 1 if x >= img.center().x() else -1
    edge = img.right() if direction == 1 else img.left()
    dx = direction
    dy = -1 if up else 1
    if warning:
        start = (x + dx * radius, y)
        bend = (edge + dx * 8, y)
        dest_y = y - 24
    else:
        start = (x + dx * radius * 0.71, y + dy * radius * 0.71)
        dest_y = y + dy * 30
        bend = (x + dx * 30, dest_y)
    end = edge + dx * 36
    path = [start, bend, (end, dest_y)]
    track(p, path, color(WHITE, 220), 3.2)
    track(p, path, accent, 1.7)
    rect = R(end - (0 if dx > 0 else 64), dest_y - 14, 64, 28)
    box(p, rect.translated(0, 2), color(INK, 20), rad=14)
    box(p, rect, accent, WHITE, 14, 1.5)
    text(p, rect.x(), dest_y - 0.5, title, 14, WHITE, 700, 64, CENTER)
    text(
        p,
        rect.x() - 20,
        dest_y + 28,
        "Locked" if locked else "Click to lock",
        12,
        DIM,
        500,
        104,
        CENTER,
    )
    return rect.adjusted(-10, -2, 10, 24)


def sweep(p, r, seconds):
    # Only drawn while a worker is actively inspecting this frame.
    p.save()
    clip(p, r)
    y = r.top() + r.height() * ((seconds * 1.13) % 1)
    length = min(120, r.height() * 0.27)
    fade = QLinearGradient(0, y - length, 0, y)
    fade.setColorAt(0, color(AC, 0))
    fade.setColorAt(1, color(AC, 88))
    box(p, R(r.x(), y - length, r.width(), length), fade, rad=0)
    line(p, r.left(), y, r.right(), y, AC, 2)
    line(p, r.left(), y - 1, r.right(), y - 1, WHITE, 0.8)
    p.restore()


def pin_mark(p, x, y, r):
    p.setBrush(Qt.NoBrush)
    for stroke, w in [(color("#082927", 125), 2.0), (color(WHITE, 214), 1.1)]:
        p.setPen(pen(stroke, w))
        for a in (14, 104, 194, 284):
            p.drawArc(R(x - r, y - r, 2 * r, 2 * r), a * 16, 60 * 16)


def flag(p, r, n, active):
    a = r.adjusted(-6, -6, 6, 6)
    p.setBrush(color(RED, 26 if active else 10))
    p.setPen(pen(color(WHITE, 215), 5))
    p.drawEllipse(a)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen("#fa2938" if active else "#e92437", 3.5 if active else 2.4))
    p.drawEllipse(a)
    x, y = a.center().x(), a.top() - 11
    circle(p, x, y, 13, "#d92732" if active else "#ad1c2a", WHITE, 1.5)
    text(p, x - 15, y, f"{n:02d}", 13, WHITE, 700, 30, CENTER, True)
