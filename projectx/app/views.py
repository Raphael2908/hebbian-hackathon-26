"""What the two cameras see right now, for the engineer's page and for GPT.

    views = Views(bench, screen)    reads both cameras twice a second and shows them on the page
    views.images()                  the newest frames, ready to put in a GPT request's content
    views.bench_jpeg()              the newest bench picture, for a warning, or None
    views.close()

The wrist camera sits on the gripper and looks out past the jaws: the arm's own point of view.
A held board shows at the bottom of its frame, which is only 320 x 240. The top-down camera is
CAMERA_OVERHEAD: on this laptop (the iPhone) or in RUA (the simulator's overview).

A frame older than FRESH_SECONDS is never handed to GPT: a camera that stopped gives no
picture, not an old one.
"""

import asyncio
import base64
import time

from projectx.agent import Bench

EVERY_SECONDS = 0.5  # how often both cameras are read
FRESH_SECONDS = 2.0  # GPT never sees an older frame
LABELS = {
    "wrist": (
        "The wrist camera, mounted on the gripper and looking out past the jaws: the arm's own "
        "point of view. A board in the jaws shows at the bottom of the picture."
    ),
    "bench": "The top-down camera, which looks down on the bench and the arm from above.",
}
# Add this to a GPT prompt that gets images(), so it knows what to do with them.
HOW_TO_LOOK = """\
Pictures from the arm's cameras may come with the phrase, taken under 2 seconds ago. Use them to \
judge distances: one step is 10 mm. For a request like "lower it to just above the bench" or \
"bring it right up to me", estimate the distance in the pictures and pick N to cover it, \
leaving a safe gap. If the pictures show a hand, a tool or the bench in the way of the move, \
pick fewer steps. If there are no pictures, decide from the words alone."""


class Views:
    def __init__(self, bench: Bench, screen=None):
        self.bench, self.screen = bench, screen
        self.frames: dict[str, tuple[bytes, float]] = {}  # name -> (jpeg, when it was read)
        self.task = asyncio.create_task(self._run())

    def images(self) -> list[dict]:
        """The newest wrist and bench frames as Responses API content items. Fresh ones only."""
        items: list[dict] = []
        for name in ("wrist", "bench"):
            jpeg = self._fresh(name)
            if jpeg:
                url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
                items.append({"type": "input_text", "text": LABELS[name]})
                items.append({"type": "input_image", "image_url": url, "detail": "low"})
        return items

    def bench_jpeg(self) -> bytes | None:
        return self._fresh("bench")

    def close(self) -> None:
        self.task.cancel()

    def _fresh(self, name: str) -> bytes | None:
        jpeg, when = self.frames.get(name, (None, 0.0))
        return jpeg if time.monotonic() - when < FRESH_SECONDS else None

    async def _grab(self, name: str) -> None:
        try:
            if name == "bench" and self.bench.laptop:
                jpeg = await asyncio.to_thread(self.bench.laptop.snapshot)
            else:
                camera = self.bench.overhead if name == "bench" else self.bench.wrist
                jpeg = (await self.bench.client.camera_jpeg(camera)).jpeg
        except Exception:
            return  # a camera that stopped leaves no fresh frame, so GPT gets none
        self.frames[name] = (jpeg, time.monotonic())
        if self.screen:
            self.screen.live(jpeg, name)

    async def _run(self) -> None:
        while True:
            await asyncio.gather(self._grab("bench"), self._grab("wrist"))
            await asyncio.sleep(EVERY_SECONDS)
