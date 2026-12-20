"""'Check for me' and "I'm done" in the app: check the joints the camera sees, and show it.

    from projectx.app.joint_check import check_now

    line = await check_now(views, screen)                  # the top-down camera's newest frame
    line = await check_now(None, screen, photos=[jpeg])    # a frame the app took itself

The arm lifts the board over the hold spot, towards the top-down camera. In the whole frame
the board is tiny (1280 px across about 900 mm of bench), so check_now() also crops the
picture to where the held board should show and enlarges it. GPT gets both, the zoom and the
whole frame, so a crop that misses the board (the phone moved, or the board was lifted
higher) can't hide it: GPT judges the board wherever it shows. The page shows the verdict in
colour, the sentence and the whole frame. It returns the same sentence for the terminal.
Pass crop=False for a photo that is already close up.

The crop is set as fractions of the frame, measured at 2:35 PM before the phone moved, so it
is only a guess now. Measure ZOOM_CENTRE again on a frame with a board in the jaws.

Bowen's local detector: with SOLDER_LOCAL=1 in the environment and SolderCheck installed
(see projectx/inspection/README.md), check_now() hands 2 or 3 distinct whole frames to
projectx.inspection in place of GPT. It runs a solder-defect model on this laptop and opens
its own viewer window. Pass picture= (the app's async picture()) so check_now() can take the
extra frames. If the detector isn't installed, gets too few frames or fails, the GPT check
runs as before.

    line = await check_now(None, screen, photos=[jpeg], picture=self.picture)
"""

import asyncio
import atexit
import base64
import inspect
import os
import shutil
import time

from projectx.agent import Problem
from projectx.app.screen import Screen
from projectx.checks import check_joints

MARKS = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "unclear": "UNCLEAR"}
# Where the held board shows in the top-down frame, as fractions of its width and height.
# Measured at 2:35 PM on a 1280 x 720 frame with EMPTY jaws: what sat at about (790, 340)
# was the arm's own wrist camera, not a board. Only a rough guess, and the phone has moved since.
ZOOM_CENTRE = (660 / 1280, 340 / 720)
ZOOM_SIZE = 480 / 1280  # the square's side, as a fraction of the frame's width
ZOOM_OUT_PX = 1200  # the zoom is enlarged to this many pixels across
# What the page says when GPT can't judge: one plain sentence, not GPT's own wording.
TOO_FAR = (
    "Too far for the top-down camera to judge: hold the solder side about 10 cm under the phone."
)
WRONG_SIDE = (
    "The solder side isn't facing the camera: turn the board over and say \"I'm done\" again."
)
NOTE = (
    "The engineer asked: check my joints. The photos come from the camera above the bench. "
    "The first is an enlarged crop of where the board should be, and may miss it. The last is "
    "the whole frame. Find the small circuit board held at the tips of the robot's white jaws "
    "in any of them and judge only its solder joints. The bare square board with a lens on "
    "top of the jaws is the arm's own camera: never judge it, nor the robot, the cables or "
    "the table."
)
NOTE_CLOSE = (
    "The engineer asked: check my joints. Judge only the solder joints of the circuit board "
    "the engineer holds up or the jaws hold at their tips. The bare square board with a lens "
    "on top of the jaws is the arm's own camera: never judge it, nor the robot or the table."
)


async def zoom(jpeg: bytes) -> bytes:
    """Crop the frame to where the held board shows and enlarge it. The frame as it was if
    ffmpeg can't, so the check still runs."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return jpeg
    (x, y), side = ZOOM_CENTRE, ZOOM_SIZE
    crop = (
        f"crop=iw*{side}:iw*{side}:"
        f"max(0\\,min(iw-iw*{side}\\,iw*{x}-iw*{side}/2)):"
        f"max(0\\,min(ih-iw*{side}\\,ih*{y}-iw*{side}/2)),"
        f"scale={ZOOM_OUT_PX}:-1:flags=lanczos"
    )
    process = await asyncio.create_subprocess_exec(
        ffmpeg, "-loglevel", "error", "-f", "image2pipe", "-i", "-", "-vf", crop,
        "-frames:v", "1", "-q:v", "2", "-f", "image2pipe", "-vcodec", "mjpeg", "-",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    out, _ = await process.communicate(jpeg)
    return out if process.returncode == 0 and out else jpeg


_link = None  # Bowen's viewer stays open between checks, and closes when the app quits


async def check_local(screen: Screen, photos: list[bytes], picture=None) -> str | None:
    """Bowen's local detector, when SOLDER_LOCAL=1 and it is installed. None to use GPT."""
    global _link
    if os.environ.get("SOLDER_LOCAL") != "1":
        return None
    from projectx.inspection.link.board_inspection import PACKAGE, PYTHON, SolderLink

    if not PYTHON.is_file() or not (PACKAGE / "viewer/weights/board.onnx").is_file():
        print(f"    local detector not installed in {PACKAGE}: using the GPT check", flush=True)
        return None
    frames = list(dict.fromkeys(photos))  # whole frames: the detector frames the board itself
    for _ in range(4):
        if len(frames) >= 3 or picture is None:
            break
        await asyncio.sleep(0.6)
        jpeg = picture()
        jpeg = await jpeg if inspect.isawaitable(jpeg) else jpeg
        if jpeg and jpeg not in frames:
            frames.append(jpeg)
    if len(frames) < 2:
        print("    local detector needs 2 distinct frames: using the GPT check", flush=True)
        return None
    if _link is None:
        _link = SolderLink()
        atexit.register(lambda: _link._disconnect())
    started = time.monotonic()
    try:
        result = await asyncio.wait_for(_link.review(frames[:3]), 25)
    except Exception as error:  # the detector's failure must not cost the engineer a check
        print(
            f"    local detector failed ({type(error).__name__}): using the GPT check", flush=True
        )
        _link._disconnect()
        return None

    kind, text = result.get("kind", "unclear"), result.get("text", "")
    screen.check(kind, text, base64.b64decode(result.get("image") or "") or None)
    seconds = time.monotonic() - started
    return f"{MARKS.get(kind, kind.upper())}: {text} (local detector, {seconds:.0f} s)"


async def check_now(
    views,
    screen: Screen,
    photos: list[bytes] | None = None,
    *,
    crop: bool = True,
    picture=None,
) -> str:
    """Check the joints in photos, or in the top-down camera's newest frame from views."""
    photos = photos or [jpeg for jpeg in [views.bench_jpeg() if views else None] if jpeg]
    if not photos:
        raise Problem("the top-down camera has no fresh picture, so the joints can't be checked")
    local = await check_local(screen, photos, picture)
    if local:
        return local
    shown = [await zoom(jpeg) for jpeg in photos] + photos if crop else photos
    check = await check_joints(shown, note=NOTE if crop else NOTE_CLOSE)
    sentence = check.sentence
    if check.verdict == "unclear":
        said = sentence.lower()
        turn = any(word in said for word in ("turn", "other side", "wrong side", "component side"))
        sentence = WRONG_SIDE if turn else TOO_FAR
    if check.faults:
        sentence += " (" + "; ".join(f"{f.kind.replace('_', ' ')}: {f.where}" for f in check.faults)
        sentence += ")"
    screen.check(check.verdict, sentence, photos[0])
    return f"{MARKS[check.verdict]}: {sentence} ({check.seconds:.0f} s)"
