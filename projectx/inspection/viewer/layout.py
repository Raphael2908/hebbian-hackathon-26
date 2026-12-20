"""Photo-first desktop layout shared by the Windows and Mac checkers."""

from math import cos, pi, sin
from time import perf_counter

from PySide6.QtGui import QLinearGradient, QPainter

from framing import PADS
from instrument import (
    AC,
    AMBER,
    CENTER,
    DIM,
    EDGE,
    INK,
    RED,
    RIGHT,
    SUB,
    WHITE,
    P,
    R,
    body,
    box,
    callout,
    circle,
    clip,
    color,
    cover,
    cross,
    flag,
    histogram,
    icon,
    line,
    pin_mark,
    scope,
    sweep,
    text,
)

GREEN = "#13804a"
BLUE_TINT = "#e3efff"
SOFT = "#f1f2f5"
RULE = "#dfe1e5"
SAVED = "Saved photos"


def limit(x, a, b):
    return max(a, min(b, x))


def tint(p, r, top, bottom, radius=0):
    g = QLinearGradient(0, r.top(), 0, r.bottom())
    g.setColorAt(0, color(top))
    g.setColorAt(1, color(bottom))
    box(p, r, g, rad=radius)


def shadow(p, r, rad=10):
    for i in (12, 9, 6, 4, 2, 1):
        box(
            p,
            r.adjusted(-i * 0.7, 1 - i * 0.37, i * 0.7, 2 + i * 0.8),
            color("#263850", 4 if i > 5 else 7),
            rad=rad + i * 0.65,
        )


class InspectionLayout:
    def paintEvent(self, e):
        p = QPainter(self)
        try:
            p.setRenderHints(
                QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing
            )
            self.scale = min(self.width() / 1210, self.height() / 756)
            p.scale(self.scale, self.scale)
            w, h = self.width() / self.scale, self.height() / self.scale
            self.rects = {}
            side = limit(w * 0.303, 370, 420)
            x = w - side
            box(p, R(0, 0, w, h), WHITE, rad=0)
            self.toolbar(p, w)
            main = R(0, 66, x, h - 66 - (0 if self.linked else 103))
            self.canvas(p, main)
            if not self.linked:
                self.photos(p, R(0, main.bottom(), x, 103))
            self.inspector_pane(p, R(x, 66, side, h - 66))
            line(p, x, 66, x, h, "#d2d6dd")
            line(p, 0, 66, w, 66, "#d6d9de")
        finally:
            p.end()

    def control(self, p, key, r, symbol, title="", *, active=False, enabled=True):
        if enabled:
            self.rects[key] = r
        hot = enabled and self.hover == key
        fg = (AC if active else INK) if enabled else "#9b9da4"
        fill = ("#d7e8ff" if hot else BLUE_TINT) if active else ("#e4e6eb" if hot else "#eff0f3")
        box(p, r, fill, rad=10)
        mid = r.center()
        if title:
            icon(p, symbol, r.x() + 19, mid.y(), 17, fg)
            text(p, r.x() + 34, mid.y() - 1, title, 14, fg, 600, r.width() - 39)
        else:
            icon(p, symbol, mid.x(), mid.y(), 18, fg)

    def toolbar(self, p, w):
        tint(p, R(0, 0, w, 66), "#ffffff", "#fafafb")
        tint(p, R(22, 15, 36, 36), "#479bff", "#0961dc", 10)
        icon(p, "logo", 40, 33, 25, WHITE)
        text(p, 70, 32, "Solder inspection", 20, INK, 700, 198, space=-0.48)
        line(p, 262, 23, 262, 43, RULE)
        circle(p, 281, 33, 3.5, "#24b466")
        text(p, 292, 32, "YOLO26m on device", 13, DIM, 500, 160)
        self.control(
            p, "full", R(w - 59, 16, 37, 34), "collapse" if self.isFullScreen() else "expand"
        )
        end = w - 70
        if hasattr(self, "voice"):
            self.control(
                p,
                "voice",
                R(end - 146, 16, 146, 34),
                "mic",
                "Turn mic off" if self.voice else "Set up voice",
                active=bool(self.voice),
            )
            end -= 161
            if self.hint:
                text(p, 455, 32, self.hint, 14, AC if self.voice else AMBER, 600, end - 455, RIGHT)
        elif self.linked:
            label = "Saved photo rehearsal" if self.rehearsal else "Connected to team app"
            text(p, end - 246, 32, label, 14, AMBER if self.rehearsal else SUB, 500, 228, RIGHT)
        else:
            self.control(
                p,
                "files",
                R(end - 143, 16, 143, 34),
                "folder",
                "Open photos",
                enabled=not self.busy,
            )

    def canvas(self, p, r):
        tint(p, r, "#f6f7f9", "#eef0f4")
        x, y = r.left() + 24, r.top() + 27
        photo = self.source == SAVED or self.rehearsal
        name = self.title
        typ = "Public example" if self.sample else "Saved photo" if photo else "Camera"
        if self.sample:
            name = "Solder bridge"
        elif self.choice in ("01", "02", "03") and self.source == SAVED:
            typ = (
                "Top view"
                if self.choice == "03"
                else ("Angle A" if self.choice == "01" else "Angle B")
            )
        icon(p, "photo" if photo else "camera", x + 8, y, 18, DIM)
        width = (
            128 if self.sample else 190 if self.choice == "files" or self.source != SAVED else 68
        )
        text(p, x + 25, y - 1, name, 16, INK, 600, width - 5, space=-0.25)
        text(p, x + 25 + width, y, typ, 14, AMBER if self.sample else DIM, 500, 121)
        end = r.right() - 24
        self.control(
            p,
            "overlay",
            R(end - 108, y - 16, 108, 32),
            "layers",
            "Overlay",
            active=self.overlay,
            enabled=bool(self.result),
        )
        if self.result and self.mode != "original":
            self.control(
                p,
                "before",
                R(end - 242, y - 16, 125, 32),
                "sparkles",
                "Original" if self.show_original else "Enhanced",
                active=not self.show_original,
            )
        self.viewport = R(r.left(), r.top() + 52, r.width(), r.height() - 105)
        v = self.viewport
        p.save()
        clip(p, v)
        if self.picture is not None:
            self.draw_photo(p, v)
        else:
            cx, cy = v.center().x(), v.center().y()
            if self.busy:
                for j in range(12):
                    a = 2 * pi * j / 12 + (perf_counter() - self.started) * 5
                    circle(p, cx + 18 * cos(a), cy - 18 + 18 * sin(a), 2.2, color(AC, 28 + 18 * j))
            else:
                icon(p, "camera", cx, cy - 16, 42, DIM)
            msg = (
                "Preparing image…"
                if self.busy
                else "Choose another source to retry"
                if self.error
                else "Camera idle"
            )
            text(p, r.x(), cy + 24, msg, 16, SUB, 500, r.width(), CENTER)
        p.restore()
        y = r.bottom() - 27
        if self.target is not None:
            text(
                p,
                x,
                y,
                f"X {round(self.target.x())}    Y {round(self.target.y())}",
                12,
                DIM,
                500,
                194,
                mono=True,
            )
        if self.picture:
            text(
                p,
                end - 170,
                y,
                f"{self.picture.width()} × {self.picture.height()} px",
                13,
                DIM,
                400,
                170,
                RIGHT,
            )
        cx = r.center().x()
        box(p, R(cx - 79, y - 15, 158, 32), color(INK, 13), rad=10)
        box(p, R(cx - 79, y - 17, 158, 32), WHITE, "#dadde3", 10)
        for key, hit in (
            ("minus", R(cx - 79, y - 17, 40, 32)),
            ("fit", R(cx - 39, y - 17, 78, 32)),
            ("plus", R(cx + 39, y - 17, 40, 32)),
        ):
            if self.result:
                self.rects[key] = hit
            fg = AC if self.hover == key else SUB if self.result else "#adb1bb"
            if key == "fit":
                text(
                    p,
                    cx - 39,
                    y - 2,
                    "Fit" if self.zoom == 1 else f"{self.zoom:.1f}×",
                    14,
                    fg,
                    600,
                    78,
                    CENTER,
                )
            else:
                icon(p, key, hit.center().x(), y - 1, 16, fg)
        for dx in [-39, 39]:
            line(p, cx + dx, y - 9, cx + dx, y + 7, EDGE)

    def draw_photo(self, p, r):
        pic = self.original if self.show_original and self.original else self.picture
        w, h = pic.width(), pic.height()
        self.mag = min((r.width() - 75) / w, (r.height() - 28) / h) * self.zoom
        dw, dh = w * self.mag, h * self.mag
        mx, my = max(0, (dw - r.width()) / 2 + 34), max(0, (dh - r.height()) / 2 + 14)
        self.offset = P(limit(self.offset.x(), -mx, mx), limit(self.offset.y(), -my, my))
        origin = r.center() + self.offset - P(dw / 2, dh / 2)
        x, y = origin.x(), origin.y()
        img = self.image_rect = R(x, y, dw, dh)
        shadow(p, img, 7)
        p.save()
        clip(p, img, 7)
        p.drawImage(img, pic)
        if self.busy:
            sweep(p, img, perf_counter() - self.started)
        elif self.overlay and self.result and not self.result.hits:
            for i in self.pins:
                pt = origin + P(*PADS[i]) * self.mag
                if i != self.selected and r.contains(pt):
                    pin_mark(p, pt.x(), pt.y(), max(6, 17.8 * self.mag))
        p.restore()
        box(p, img, None, color(INK, 38), 7)
        if not self.overlay or not self.result:
            return
        for i, hit in enumerate(self.result.hits):
            a, b, u, v = hit.box
            focus = R(x + a * self.mag, y + b * self.mag, (u - a) * self.mag, (v - b) * self.mag)
            flag(p, focus, i + 1, i == self.flag_index)
            if i == self.flag_index and self.zoom == 1:
                label = f"{hit.score:.0%}" if hit.score is not None else "Pin gap"
                self.rects["lock"] = callout(
                    p,
                    focus.center(),
                    label,
                    RED,
                    r,
                    img,
                    focus.width() / 2 + 6,
                    self.pinned,
                    warning=True,
                )
        if self.target is None or self.result.hits or self.result.issue:
            return
        pt = origin + self.target * self.mag
        px, py = pt.x(), pt.y()
        if r.contains(pt):
            radius = max(14, 20 * self.mag)
            circle(p, px, py, radius, None, WHITE, 4.8)
            circle(p, px, py, radius, None, AC, 2.6)
            cross(p, px, py, color(INK, 130), radius + 6, radius - 4, 3)
            cross(p, px, py, WHITE, radius + 6, radius - 4, 1.4)
            if self.selected is not None and self.zoom == 1:
                self.rects["lock"] = callout(
                    p,
                    pt,
                    f"P{self.selected + 1:02d}",
                    AC,
                    r,
                    img,
                    radius,
                    self.pinned,
                    up=self.selected // 8 in (1, 3, 5, 7, 8),
                )

    def photos(self, p, r):
        line(p, r.left(), r.top(), r.right(), r.top(), EDGE)
        slots = [
            ("01", "Photo 1", "Angle A"),
            ("02", "Photo 2", "Angle B"),
            ("03", "Photo 3", "Top view"),
            ("bridge", "Example", "Solder bridge"),
        ]
        x = r.left() + 18
        cy = r.center().y()
        if hasattr(self, "voice"):
            slots.append(("files", "Open photos", ""))
        sizes = (
            [0.185, 0.185, 0.185, 0.236, 0.209] if len(slots) == 5 else [0.226, 0.226, 0.226, 0.322]
        )
        for i, (key, title, sub) in enumerate(slots):
            w = (r.width() - 36 - 8 * (len(slots) - 1)) * sizes[i]
            a = R(x, cy - 34, w, 68)
            if not self.busy:
                self.rects[key] = a
            active = self.choice == key and self.source == SAVED
            if active:
                box(p, a, BLUE_TINT, rad=12)
            elif self.hover == key and not self.busy:
                box(p, a, SOFT, rad=12)
            fg = AC if active else INK
            if key == "files":
                box(
                    p,
                    a.adjusted(2, 7, -2, -7),
                    BLUE_TINT if active else SOFT if self.hover == key else WHITE,
                    EDGE,
                    11,
                )
                icon(p, "folder", x + 25, cy, 21, fg)
                text(p, x + 43, cy - 1, title, 14, fg, 600, w - 47)
            else:
                tile = R(x + 10, cy - 24, 46, 48)
                if key in self.thumbs:
                    cover(p, tile, self.thumbs[key], 7)
                if active:
                    box(p, tile.adjusted(-2, -2, 2, 2), None, AC, 9, 1.8)
                text(p, x + 67, cy - 10, title, 14, fg, 600, w - 68)
                text(p, x + 67, cy + 10, sub, 12, SUB, 400, w - 68)
            x += w + 8

    def inspector_pane(self, p, r):
        result = self.result
        x, y, w = r.x() + 25, r.top(), r.width() - 50
        end = x + w
        title, note, accent, symbol = (
            "Ready to capture",
            "Frame all four corners and focus on the joints.",
            AC,
            "camera",
        )
        if self.busy:
            title = (
                "Inspecting…"
                if self.picture
                else ("Loading photo…" if self.source == SAVED else "Capturing…")
            )
            note = (
                "Checking for solder bridges and solder volume."
                if self.picture
                else "Preparing the selected photo."
                if self.source == SAVED
                else "Waiting for steady frames."
            )
            symbol = "scan"
        elif self.error:
            title = "No result"
            note = self.error
            accent, symbol = AMBER, "alert"
        elif result and result.issue:
            title, note, accent, symbol = "Retake photo", result.issue, AMBER, "retake"
        elif result and result.hits:
            title, accent, symbol = result.title, RED, "alert"
            note = (
                result.reason
                if len({h.kind for h in result.hits}) == 1
                else "Inspect each marked area under magnification."
            )
        elif result:
            title, note, accent, symbol = (
                "No flags raised",
                "No visible issue detected. Verify the joints under magnification.",
                GREEN,
                "check",
            )
        text(p, x, y + 30, "Inspection", 15, SUB, 600, w - 112)
        if result or self.busy:
            t = self.seconds if result else perf_counter() - self.started
            icon(p, "clock", end - 68, y + 31, 15, DIM)
            text(p, end - 57, y + 30, f"{t:.2f} s", 13, DIM, 500, 57, RIGHT)
        circle(p, x + 14, y + 69, 14, accent)
        icon(p, symbol, x + 14, y + 69, 19, WHITE)
        text(p, x + 40, y + 67, title, 25, INK, 700, w - 39, space=-0.54)
        body(p, x, y + 94, w, 56, note, 15 if len(note) < 81 else 13, SUB)
        line(p, x, y + 154, end, y + 154, RULE)
        cy = y + 182
        text(
            p,
            x,
            cy,
            "Photo detail" if result and result.issue else "Joint detail",
            17,
            INK,
            600,
            w - 142,
            space=-0.25,
        )
        has_camera = hasattr(self, "voice")
        controls_h = 158 if has_camera else 115
        controls_y = r.bottom() - controls_h
        data_h = 144 if result and (result.issue or result.hits) else 151
        detail_height = controls_y - (cy + 25) - data_h
        small = R(x, cy + 25, w, detail_height)
        if result:
            zoom = 2.15
            if result.hits:
                a, b, u, v = result.hits[self.flag_index].box
                zoom = limit(
                    min((w - 13) / (u - a + 25), (detail_height - 6) / (v - b + 10)), 0.25, 2.6
                )
            text(
                p,
                end - 155,
                cy,
                ("Locked   " if self.pinned else "") + f"{zoom / self.mag:.1f}×",
                14,
                AC if self.pinned else SUB,
                500,
                155,
                RIGHT,
            )
            pix = self.original if self.show_original else self.picture
            scope(p, small, pix, self.target, zoom, "#ff6868" if result.hits else WHITE)
            label = (
                f"P{self.selected + 1:02d}"
                if self.selected is not None
                else f"#{self.flag_index + 1:02d}"
                if result.hits
                else ""
            )
            if label:
                box(p, R(x + 10, small.y() + 10, 47, 23), color("#141619", 198), rad=7)
                text(p, x + 10, small.y() + 21, label, 13, WHITE, 600, 47, CENTER)
        else:
            box(p, small, SOFT, rad=10)
            icon(p, "focus", small.center().x(), small.center().y(), 32, "#a1a9b8")
        base = small.bottom()
        if result and result.hits:
            n = len(result.hits)
            start = self.flag_index // 2 * 2
            for i in range(start, min(n, start + 2)):
                hit = result.hits[i]
                rect = R(x - 4, base + 13 + 40 * (i - start), w + 8, 37)
                key = f"flag:{i}"
                self.rects[key] = rect
                a = rect.center().y()
                if self.flag_index == i or self.hover == key:
                    box(p, rect, "#fff0f1", rad=9)
                circle(p, x + 16, a, 11, RED if i == self.flag_index else WHITE, RED, 1.3)
                text(
                    p,
                    x + 3,
                    a - 1,
                    str(i + 1),
                    12,
                    WHITE if i == self.flag_index else RED,
                    700,
                    26,
                    CENTER,
                )
                text(
                    p, x + 38, a - 1, hit.kind.replace("_", " ").capitalize(), 14, INK, 600, w - 121
                )
                label = f"{hit.score:.0%}" if hit.score is not None else "Pin gap"
                text(p, end - 83, a - 1, label, 15, RED, 600, 75, RIGHT)
            foot = (
                "←  →  Browse warnings"
                if n > 2
                else "Model scores on a public test photo"
                if self.sample
                else "Select a warning to magnify it."
            )
            text(p, x, base + 111, foot, 13, DIM, 500, w)
        elif result and result.issue:
            text(p, x, base + 30, "For a clearer photo", 16, INK, 600, w)
            body(
                p,
                x,
                base + 49,
                w,
                78,
                "Keep the board flat and fill the frame. Leave a small border around all four edges and focus on the pins.",
                14,
                SUB,
            )
        else:
            shot = result.shot if result else None
            valid = shot is not None and shot.corners is not None
            stats = [
                ("Pin layout", f"{shot.matched}/72" if valid else "—"),
                ("Focus", str(round(shot.focus)) if valid else "—"),
                ("Glare", f"{shot.glare:.1%}" if valid else "—"),
            ]
            for i, (name, num) in enumerate(stats):
                left = x + i * (w + 17) / 3
                if i:
                    line(p, left - 15, base + 22, left - 15, base + 63, RULE)
                text(p, left, base + 27, name, 13, DIM, 500, 95)
                text(p, left, base + 52, num, 21, INK, 600, 104, space=-0.36)
            line(p, x, base + 82, end, base + 82, RULE)
            text(p, x, base + 113, "Brightness", 13, DIM, 500, 84)
            histogram(p, R(x + 94, base + 95, w - 94, 34), self.bins, AC)
        line(p, x, controls_y, end, controls_y, RULE)
        if has_camera:
            a = R(x - 3, controls_y + 9, w + 6, 36)
            if not self.busy:
                self.rects["source"] = a
            if self.hover == "source" and not self.busy:
                box(p, a, SOFT, rad=8)
            icon(p, "photo" if self.source == SAVED else "camera", x + 11, a.center().y(), 18, SUB)
            text(p, x + 28, a.center().y() - 1, "Source", 14, SUB, 500, 65)
            text(p, x + 93, a.center().y() - 1, self.source, 14, INK, 600, w - 116, RIGHT)
            icon(p, "down", end - 8, a.center().y(), 16, AC)
        main = R(x, r.bottom() - 98, w, 46)
        cy = main.center().y()
        if self.linked:
            box(p, main, BLUE_TINT, rad=11)
            title = (
                "Reviewing frames…"
                if self.busy
                else "Photo rehearsal"
                if self.rehearsal
                else "Say “Check my solder”"
            )
            text(p, x, cy - 1, title, 16, AC, 600, w, CENTER)
        else:
            if not self.busy:
                self.rects["check"] = main
            basecolor = "#0a60c5" if self.hover == "check" else "#0675eb"
            box(p, main, "#a1acbb" if self.busy else basecolor, rad=11)
            icon(p, "scan", x + 23, cy, 21, WHITE)
            text(
                p,
                x + 43,
                cy - 1,
                "Checking…" if self.busy else "Check my solder",
                17,
                WHITE,
                600,
                w - 108,
            )
            box(p, R(end - 62, cy - 11, 49, 22), color(WHITE, 35), rad=5)
            text(p, end - 62, cy - 1, "Space", 12, WHITE, 500, 49, CENTER)
        text(
            p,
            x,
            r.bottom() - 27,
            "Visual only. Electrical contact is unverified.",
            13,
            DIM,
            400,
            w,
            CENTER,
        )
