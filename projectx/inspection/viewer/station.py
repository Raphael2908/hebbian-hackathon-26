"""Portable photo and linked inspection window. No direct hardware access."""

import logging
import queue
import sys
import threading
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from detector import ROOT
from framing import PADS, decode, frame, measure
from inspection import Inspector
from instrument import AC, BASE, P, R, as_image, icon
from layout import InspectionLayout
from lighting import choose_mode, correct

logger = logging.getLogger(__name__)
SAVED = "Saved photos"
TITLES = {
    "01": "Photo 1",
    "02": "Photo 2",
    "03": "Photo 3",
    "bridge": "Bridge example",
    "files": "Load photos",
}


def limit(a, low, high):
    return max(low, min(high, a))


def photo_path(key):
    if key == "bridge":
        return ROOT / "examples/0016.jpg"
    return ROOT / "photos" / (key + ".png")


def start_thread(fn):
    threading.Thread(target=fn, daemon=True).start()


class Desk(InspectionLayout, QWidget):
    def __init__(self, linked=False, rehearsal=False):
        super().__init__()
        self.setWindowTitle("Solder inspection")
        self.setMinimumSize(940, 580)
        screen = self.screen().availableGeometry()
        self.resize(min(1370, screen.width() - 50), min(836, screen.height() - 62))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        logo = QPixmap(64, 64)
        logo.fill(QColor(BASE))
        p = QPainter(logo)
        p.setRenderHint(QPainter.Antialiasing)
        icon(p, "logo", 32, 32, 52, AC)
        p.end()
        self.setWindowIcon(QIcon(logo))
        self.scale = 1
        self.rects = {}
        self.hover = ""
        self.linked = linked
        self.rehearsal = rehearsal
        self.source = ("Rehearsal" if rehearsal else "Overhead") if linked else SAVED
        self.choice = "03"
        self.paths = [photo_path("03")]
        self.overlay = True
        self.show_original = False
        self.epoch = 0
        self.dialog = False
        self.q = queue.Queue()
        self.inspector = None
        self.busy = False
        self.closed = False
        self.thumbs = {}
        self.viewport = R()
        self.reset()
        self.tick = QTimer(self)
        self.tick.setInterval(28)
        self.tick.timeout.connect(self.poll)
        self.tick.start()
        if not linked:
            QTimer.singleShot(20, self.begin)
            start_thread(self.thumbnails)

    def reset(self):
        self.result = None
        self.show_original = False
        self.picture = None
        self.original = None
        self.error = ""
        self.pins = []
        self.bins = None
        self.seconds = 0.0
        self.mode = "original"
        self.zoom = 1.0
        self.offset = P()
        self.target = None
        self.selected = None
        self.pinned = False
        self.drag = None
        self.flag_index = 0
        self.image_rect = R()
        self.epoch += 1

    def thumbnails(self):
        for k in ("03", "bridge", "01", "02"):
            try:
                im = decode(photo_path(k))
                if k != "bridge":
                    im = frame(im).image
                scale = 150 / max(im.shape[:2])
                self.q.put(
                    (
                        "thumb",
                        (
                            k,
                            as_image(
                                cv2.resize(
                                    im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                                )
                            ),
                        ),
                    )
                )
            except (OSError, ValueError, cv2.error):
                logger.debug("No preview for %s", k, exc_info=True)

    @property
    def sample(self):
        return self.source == SAVED and self.choice == "bridge"

    @property
    def title(self):
        if self.source != SAVED:
            return self.source
        if self.choice == "files":
            idx = 0 if not self.result else self.result.selected
            return self.paths[idx].name
        return TITLES[self.choice]

    def select(self, key):
        if self.linked or self.busy:
            return
        if key == "files":
            self.dialog = True
            self.epoch += 1
            try:
                paths, _ = QFileDialog.getOpenFileNames(
                    self, "Select 1–3 photos of your board", "", "Photos (*.png *.jpg *.jpeg)"
                )
            finally:
                self.dialog = False
                self.epoch += 1
            if not paths:
                return
            if len(paths) > 3:
                self.reset()
                self.error = "Select up to three photos at a time."
                self.update()
                return
            self.paths = [Path(f) for f in paths]
        else:
            self.paths = [photo_path(key)]
        self.choice = key
        self.source = SAVED
        self.begin()

    def begin(self, frames=None):
        if self.linked and not frames:
            return
        if self.busy or self.closed or self.dialog:
            return
        self.reset()
        self.busy = True
        self.started = perf_counter()
        source = self.source
        paths = self.paths[:]
        sample = self.sample
        self.update()

        def work():
            try:
                if self.inspector is None:
                    self.inspector = Inspector(
                        on_view=lambda image: self.q.put(("frame", as_image(image)))
                    )
                if source == SAVED:
                    photos = [decode(p) for p in paths]
                else:
                    photos = [decode(jpeg) for jpeg in frames]
                result = (
                    self.inspector.example(photos[0])
                    if sample
                    else self.inspector.check(photos, live=source != SAVED)
                )
                shot = result.shot
                mode = "original" if result.issue else choose_mode(shot.image)
                original = as_image(shot.image)
                preview = as_image(correct(shot.image, mode)) if mode != "original" else original
                gray = cv2.cvtColor(shot.image, cv2.COLOR_BGR2GRAY)
                bins = np.bincount(gray.ravel(), minlength=256).reshape(64, 4).sum(axis=1)
                pins = []
                if shot.corners is not None and not result.issue:
                    measure(shot.image, matched_ids=pins)
                self.q.put(
                    (
                        "result",
                        (
                            result,
                            mode,
                            original,
                            preview,
                            pins,
                            bins,
                            perf_counter() - self.started,
                        ),
                    )
                )
            except Exception as e:
                logger.debug("Inspection worker failed", exc_info=True)
                self.q.put(("error", str(e)[:165] or "Could not inspect this view."))

        start_thread(work)

    def display(self, payload):
        (
            self.result,
            self.mode,
            self.original,
            self.picture,
            self.pins,
            self.bins,
            self.seconds,
        ) = payload
        self.busy = False
        self.epoch += 1
        if self.result.hits:
            self.flag_target(0)
        elif self.pins:
            self.selected = min(self.pins, key=lambda n: abs(n - 35))
            self.target = P(*PADS[self.selected])
        else:
            self.target = P(self.picture.width() / 2, self.picture.height() / 2)

    def poll(self):
        dirty = self.busy
        while not self.q.empty():
            k, v = self.q.get_nowait()
            dirty = True
            if k == "thumb":
                key, thumb = v
                self.thumbs[key] = thumb
            elif k == "frame":
                self.picture = v
            elif k == "result":
                self.display(v)
            elif k == "error":
                self.busy = False
                self.reset()
                self.error = v
        if dirty:
            self.update()

    def closeEvent(self, e):
        self.closed = True
        self.tick.stop()
        super().closeEvent(e)

    def flag_target(self, i):
        self.flag_index = i
        hit = self.result.hits[i]
        x, y, u, v = hit.box
        self.target = P((x + u) / 2, (y + v) / 2)
        self.selected = None

    def full(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def point(self, pos):
        return pos / self.scale

    def locate(self, pt):
        if not self.result or self.image_rect.isEmpty():
            return
        if not self.image_rect.contains(pt):
            return
        pos = (pt - self.image_rect.topLeft()) / self.mag
        nearest = None
        if self.pins:
            nearest = min(self.pins, key=lambda n: (P(*PADS[n]) - pos).manhattanLength())
            if (P(*PADS[nearest]) - pos).manhattanLength() < 33:
                pos = P(*PADS[nearest])
            else:
                nearest = None
        if self.result.hits:
            for i, h in enumerate(self.result.hits):
                x, y, u, v = h.box
                if R(x, y, u - x, v - y).contains(pos):
                    self.flag_target(i)
                    break
            else:
                return False
        else:
            self.target = pos
            self.selected = nearest
        self.update()
        return True

    def set_zoom(self, z, anchor=None):
        if not self.result:
            return
        k = limit(z, 1, 5)
        if k == 1:
            self.offset = P()
        else:
            dest = anchor if anchor is not None else self.viewport.center()
            v = dest - self.viewport.center()
            self.offset = v - (v - self.offset) * (k / self.zoom)
        self.zoom = k
        self.update()

    def keyPressEvent(self, e):
        k = e.key()
        if e.isAutoRepeat():
            return
        if k == Qt.Key_F11:
            self.full()
        elif k == Qt.Key_Escape:
            if self.isFullScreen():
                self.showNormal()
            else:
                self.pinned = False
                self.set_zoom(1)
        elif k == Qt.Key_Space:
            self.begin()
        elif k == Qt.Key_O and e.modifiers() & Qt.ControlModifier:
            self.select("files")
        elif k in (Qt.Key_Equal, Qt.Key_Plus):
            self.set_zoom(self.zoom * 1.35)
        elif k == Qt.Key_Minus:
            self.set_zoom(self.zoom / 1.35)
        elif k == Qt.Key_0:
            self.set_zoom(1)
        elif k == Qt.Key_H:
            self.overlay = not self.overlay
            self.update()
        elif Qt.Key_1 <= k <= Qt.Key_4:
            self.select(list(TITLES)[k - Qt.Key_1])
        elif k in (Qt.Key_Left, Qt.Key_Right) and self.result and self.result.hits:
            self.flag_target(
                (self.flag_index + (-1 if k == Qt.Key_Left else 1)) % len(self.result.hits)
            )
            self.pinned = True
            self.set_zoom(1)
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        pt = self.point(e.position())
        if self.viewport.contains(pt):
            self.set_zoom(self.zoom * (1.22 ** (e.angleDelta().y() / 120)), pt)

    def mouseMoveEvent(self, e):
        pos = self.point(e.position())
        if self.drag is not None and self.zoom > 1:
            origin, offset = self.drag
            self.offset = offset + pos - origin
            self.setCursor(Qt.ClosedHandCursor)
            self.update()
            return
        old = self.hover
        self.hover = next((k for k, r in self.rects.items() if r.contains(pos)), "")
        if self.hover:
            self.setCursor(Qt.PointingHandCursor)
        elif self.viewport.contains(pos) and self.result:
            self.setCursor(Qt.CrossCursor)
            if self.image_rect.contains(pos) and not self.pinned:
                self.locate(pos)
        else:
            self.setCursor(Qt.ArrowCursor)
        if old != self.hover:
            self.update()

    def leaveEvent(self, e):
        self.hover = ""
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = self.point(e.position())
        key = next((k for k, r in self.rects.items() if r.contains(pos)), "")
        if key == "full":
            self.full()
        elif key == "lock":
            self.pinned = not self.pinned
        elif key == "check":
            self.begin()
        elif key == "overlay":
            self.overlay = not self.overlay
        elif key == "before":
            self.show_original = not self.show_original
        elif key == "minus":
            self.set_zoom(self.zoom / 1.35)
        elif key == "plus":
            self.set_zoom(self.zoom * 1.35)
        elif key == "fit":
            self.set_zoom(1)
        elif key in TITLES:
            self.select(key)
        elif key.startswith("flag:"):
            self.flag_target(int(key[5:]))
            self.pinned = True
            self.set_zoom(1)
        elif self.result and self.viewport.contains(pos) and self.image_rect.contains(pos):
            self.drag = (pos, self.offset)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            pos = self.point(e.position())
            if (pos - self.drag[0]).manhattanLength() < 5:
                previous = self.target
                if self.locate(pos):
                    self.pinned = not (self.pinned and previous == self.target)
                else:
                    self.pinned = False
            self.drag = None
            self.setCursor(Qt.CrossCursor)
            self.update()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    w = Desk()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
