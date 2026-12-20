"""Local rehearsal without the team app, network, cameras, microphones or motors."""

import asyncio
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME / "link"))
sys.path.insert(0, str(HOME / "viewer"))
if "--show" not in sys.argv:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
import cv2
from board_inspection import PACKAGE, SolderLink, is_check

from framing import decode, frame
from inspection import Inspector


class Screen:
    latest = None

    def check(self, kind, text, picture=None):
        self.latest = (kind, text, picture)
        print(kind.upper(), text, flush=True)


async def run():
    assert is_check("Hey Jarvis, check my solder.") and is_check("Check for me")
    assert not is_check("Stop. Check my solder.") and not is_check("Open gripper")
    board = decode(PACKAGE / "viewer/photos/03.png")
    assert frame(board).matched == 72
    angled = decode(PACKAGE / "viewer/photos/01.png")
    assert not frame(angled).ready
    inspector = Inspector()
    example = inspector.example(decode(PACKAGE / "viewer/examples/0016.jpg"))
    print("Public example:", len(example.hits), "flagged areas")
    assert len(example.hits) == 2 and all(h.kind == "solder_bridge" for h in example.hits)
    del inspector

    # JPEG variants exercise the linked path. They do not establish live accuracy.
    def burst(image):
        return iter(
            cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()
            for q in [95, 94, 93]
        )

    link = SolderLink(rehearsal=True)
    screen = Screen()
    try:
        link.start(lambda: None, screen, moving=True)
        assert screen.latest[0] == "unclear" and link.task is None
        link.start(lambda: None, screen)
        await link.task
        assert screen.latest[0] == "unclear" and "fresh" in screen.latest[1]
        link.start(burst(angled).__next__, screen)
        await link.task
        assert screen.latest[0] == "unclear" and screen.latest[2]
        link.start(burst(board).__next__, screen)
        await link.task
        assert screen.latest[0] == "pass" and decode(screen.latest[2]).shape[:2] == (810, 720)
        if "--show" in sys.argv:
            await asyncio.to_thread(input, "Press Return to close the rehearsal.")
        print("Saved image and linked viewer tests passed. No devices used.")
    finally:
        await link.close()


if __name__ == "__main__":
    asyncio.run(run())
