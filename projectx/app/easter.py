"""An easter egg: say "Jarvis, jerk it a little" and the arm bobs up and down.

    if easter.heard(text):                            the phrase, even when the speech model
        line = await easter.wiggle(holder, say=show)  gets "Jarvis" wrong or drops it

wiggle() moves the jaws about 100 mm up and down, BOBS times (7), and ends where it started. It works
with or without a board in the jaws, and never opens them. It moves the arm only through the
hold lane's act("higher") and act("lower"), so every 10 mm step is checked with the arm
first, stays inside the hold lane's height limits and keeps its speed cap. When the limits
leave less than 100 mm, it bobs as far as they allow and says how far. From the hold spot,
160 mm up, it goes up to 200 mm, down to 100, up to 200, down to 100, and back to 160: 40
steps of 10 mm. If the arm refuses the first step up, it bobs below the start instead. On
the simulator, 20 Dec, it did: the arm can't go higher there, so it bobbed 80 mm (down to the
80 mm limit) twice and came back to 160 mm, in 18 s.

"Stop" ends it at once, like any other move: the arm freezes where it is.

How the app wires it in, in projectx/app/__main__.py:

    from projectx.app import easter

    # App.listen(): the phrase never goes to GPT. Replace the two lines after
    # `reading = None` with:
                if self.for_gpt_agent(text) is None and not easter.heard(text):
                    reading = asyncio.create_task(self.read(text))

    # App.carry_out(): first thing inside `try:`, before `request = ...`
            if easter.heard(text):
                show(await easter.wiggle(self.holder, say=show))
                return

A Problem from wiggle() reaches carry_out's own `except Problem`, so GPT explains it on the
page like any other. A "stop" during the bob freezes the arm through freeze() as usual.

Try heard() alone:
    uv run python -m projectx.app.easter "Jarvis, jerk it a little"
"""

import re
import sys
from collections.abc import Callable

from projectx.agent import Problem
from projectx.hold import HEIGHT_LIMITS_MM, STEP_MM, Holder

TRAVEL_MM = 100  # from the top of a bob to the bottom
BOBS = 7  # how many times it goes up and down. Raphael's choice
# "Jarvis" and how a speech model in a noisy hall may write it down.
JARVIS = {"jarvis", "javis", "jervis", "travis", "jarvas", "jarvus", "jarviss"}


class _Stopped(Exception):
    """The engineer said stop: end the bob where the arm froze."""


def heard(text: str) -> bool:
    """True when the phrase is "Jarvis, jerk it a little", or close to it."""
    said = re.sub(r"[^a-z]+", " ", text.lower()).split()
    if "jerk" not in said or "stop" in said:
        return False
    return bool(JARVIS & set(said)) or " it a little " in f" {' '.join(said)} "


async def wiggle(holder: Holder, times: int = BOBS, say: Callable[[str], None] = print) -> str:
    """Bob the jaws about TRAVEL_MM up and down `times` times, then go back. A line for the screen.

    Needs the arm at the hold spot, so after holder.present(). Raises Problem when the arm
    can't bob at all, after it tried to get back to where it started.
    """
    low, high = HEIGHT_LIMITS_MM
    start = await _height(holder)
    room_up = max(0, int((high - start) // STEP_MM))  # whole steps, as act() takes them
    room_down = max(0, int((start - low) // STEP_MM))
    floor = start - room_down * STEP_MM
    steps = min(TRAVEL_MM // STEP_MM, room_up + room_down)
    if not steps:
        raise Problem(
            f"the arm has no room to bob: the jaws are {start:.0f} mm up and the limits are "
            f"{low} to {high} mm"
        )
    say(f"Jarvis: jerking it a little, {steps * STEP_MM} mm up and down")
    try:
        try:
            # Up first, as far as the travel and the limits allow.
            top = await _go(holder, start + min(room_up, steps) * STEP_MM)
        except Problem:
            top = await _height(holder)  # no room above after all: bob below the start
        bottom = top
        for _ in range(max(1, times)):
            top = await _go(holder, top)
            bottom = await _go(holder, max(floor, top - TRAVEL_MM))
        end = await _go(holder, start)
    except _Stopped:
        return "stopped mid-jerk. The arm holds still"
    except Problem:
        if not holder.stopped:
            try:
                await _go(holder, start)
            except (Problem, _Stopped):
                pass
        if holder.stopped:
            return "stopped mid-jerk. The arm holds still"
        raise
    travel = top - bottom
    if travel < STEP_MM:
        raise Problem(f"the arm could not bob here. It stayed {end:.0f} mm up")
    line = f"a little jerk, as asked: {travel:.0f} mm up and down, {max(1, times)} times"
    if abs(end - start) > 2:
        return f"{line}. It ended {end:.0f} mm up, not {start:.0f}"
    return f"{line}, and back at {end:.0f} mm up"


async def _go(holder: Holder, height: float) -> float:
    """Move the jaws to `height` in 10 mm steps through act(). Gives the height they reached.

    act() stops short without raising when a later step is refused, so the reached height
    can be short of `height`. It raises Problem only when the first step is refused.
    """
    steps = round((height - await _height(holder)) / STEP_MM)
    if steps:
        try:
            await holder.act("higher" if steps > 0 else "lower", abs(steps))
        except Problem:
            if not holder.stopped:
                raise
        if holder.stopped:  # act() itself ends its steps on a stop
            raise _Stopped
    return await _height(holder)


async def _height(holder: Holder) -> float:
    """How high the jaws are, in mm above the bench. Only reads the arm: nothing moves."""
    if holder.position is not None:
        return holder.position[2]
    tool = (await holder.client.arm(holder.arm_name).state()).tool
    return round(tool.position[2] * 1000, 1)


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "Jarvis, jerk it a little"
    print(f"{text!r}: {'the easter egg' if heard(text) else 'not the easter egg'}")
