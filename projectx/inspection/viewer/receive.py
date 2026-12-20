"""Receive only app-provided frames on stdin. Return a visual review over stdout."""

import base64
import json
import queue
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from station import Desk


def report(result):
    if result.issue:
        kind, sentence = "unclear", "Retake photo. " + result.issue
    elif result.hits:
        kind, sentence = "warn", result.title + ". " + result.reason
    else:
        kind, sentence = (
            "pass",
            "No visible flags in two views. Verify by eye. Electrical contact is untested.",
        )
    # Draw in the same coordinates used for inference, on a copy of the selected frame.
    image = result.shot.image.copy()
    for n, hit in enumerate(result.hits, 1):
        x, y, u, v = map(round, hit.box)
        point = ((x + u) // 2, (y + v) // 2)
        axes = ((u - x) // 2 + 7, (v - y) // 2 + 7)
        cv2.ellipse(image, point, axes, 0, 0, 360, (12, 5, 46), 7, cv2.LINE_AA)
        cv2.ellipse(image, point, axes, 0, 0, 360, (50, 44, 252), 4, cv2.LINE_AA)
        label = (point[0], max(17, y - 21))
        cv2.circle(image, label, 14, (30, 30, 225), -1, cv2.LINE_AA)
        cv2.putText(
            image,
            str(n),
            (label[0] - 6, label[1] + 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
    ratio = min(1, 1200 / max(image.shape[:2]))
    if ratio < 1:
        image = cv2.resize(image, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise ValueError("Could not encode the result")
    return {"kind": kind, "text": sentence, "image": base64.b64encode(data).decode("ascii")}


def main():
    rehearsal = "--rehearsal" in sys.argv
    app = QApplication([])
    app.setStyle("Fusion")
    w = Desk(linked=True, rehearsal=rehearsal)
    inbox = queue.Queue()
    pending = False

    def read():
        try:
            for line in sys.stdin.buffer:
                inbox.put(line)
        finally:
            inbox.put(None)

    def send(result):
        if rehearsal:
            result["text"] = "Saved photo test. " + result["text"]
        print(json.dumps(result), flush=True)

    def poll():
        nonlocal pending
        if pending and not w.busy:
            pending = False
            if w.error or not w.result:
                send(dict(kind="unclear", text=w.error or "No result.", image=""))
            else:
                send(report(w.result))
        if not pending and not inbox.empty():
            line = inbox.get_nowait()
            if line is None:
                app.quit()
                return
            try:
                frames = [base64.b64decode(s, validate=True) for s in json.loads(line)]
                if not 2 <= len(frames) <= 3 or len(set(frames)) != len(frames):
                    raise ValueError("Need two distinct frames.")
                w.show()
                w.begin(frames)
                pending = True
            except ValueError:
                send(dict(kind="unclear", text="Invalid camera burst. Retake photo.", image=""))

    timer = QTimer(w)
    timer.timeout.connect(poll)
    timer.start(35)
    threading.Thread(target=read, daemon=True).start()
    app.exec()


if __name__ == "__main__":
    main()
