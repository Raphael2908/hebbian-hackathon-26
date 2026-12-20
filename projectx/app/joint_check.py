"""'Check for me' in the app: check the joints in what the camera sees now, and show it.

    from projectx.app.joint_check import check_now

    line = await check_now(views, screen)                  # the top-down camera's newest frame
    line = await check_now(views, screen, photos=[jpeg])   # photos the hold lane took instead

The engineer, or the arm, holds the solder side up to the top-down camera. The check runs on
that camera's frame (the wrist camera's 320 x 240 is too coarse for a joint). The page shows
the verdict in colour, GPT's sentence and the photo it judged. It returns the same sentence
for the terminal.
"""

from projectx.agent import Problem
from projectx.app.screen import Screen
from projectx.app.views import Views
from projectx.checks import check_joints

MARKS = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "unclear": "UNCLEAR"}


async def check_now(views: Views, screen: Screen, photos: list[bytes] | None = None) -> str:
    photos = photos or [jpeg for jpeg in [views.bench_jpeg()] if jpeg]
    if not photos:
        raise Problem("the top-down camera has no fresh picture, so the joints can't be checked")
    note = "The engineer asked: check my joints. The solder side should face the camera."
    check = await check_joints(photos, note=note)
    sentence = check.sentence
    if check.faults:
        sentence += " (" + "; ".join(f"{f.kind.replace('_', ' ')}: {f.where}" for f in check.faults)
        sentence += ")"
    screen.check(check.verdict, sentence, photos[0])
    return f"{MARKS[check.verdict]}: {sentence} ({check.seconds:.0f} s)"
