"""The demo at the bench: the engineer speaks, the arm holds the board and moves it.

uv run python -m projectx.app                    listen to the mic and open the engineer's page
uv run python -m projectx.app --typed            type in the terminal in place of speaking
uv run python -m projectx.app --sim-part         the bench simulator's hand gives the arm a part
uv run python -m projectx.app "show me the board"    one request to GPT, then quit
./scripts/real_arm.sh uv run python -m projectx.app --real-arm    the real arm. Someone must watch it

Every phrase goes to the hold lane first: hold this, closer to me, further, lower, higher,
release, put it down, stop. A spoken phrase that starts with "arm" ("arm, show me the
board") goes to GPT instead, which drives the arm through RUA, but only while the jaws are
empty: GPT never moves a held board. Other talk is ignored, so talk in the hall moves nothing.

When the arm, a camera, the mic or GPT has a problem, GPT tells the engineer in one sentence
on the page, with a camera picture.
"""

import argparse
import ast
import asyncio
import base64
import contextlib
import os
import re
import sys
import threading
import time
from collections.abc import AsyncIterator

from hebbian_rua.client.environment import load_environment

from projectx.camera.grid import draw as draw_grid
from projectx.agent import DEFAULT_MODEL, Bench, Problem, connect
from projectx.app import easter
from projectx.app.joint_check import check_now
from projectx.app.screen import Screen
from projectx.hold import ACTIONS, Holder

WAKE_WORD = "arm"  # a spoken phrase reaches GPT only when it starts with this word
LISTENING = "Mic on, listening"
EXPLAIN = """\
You speak for a robot arm that holds a circuit board for an electronics engineer while they
solder. Something went wrong. Tell the engineer in one short sentence, under 20 words, what
went wrong and what they can do next. The arm knows these spoken commands: hold this, closer
to me, further, lower, higher, put it down, stop. No greeting, no apology."""


def show(line: str) -> None:
    print(f"    {line}", flush=True)


# "Jerk" as the speech model wrote it in the hall on 20 Dec: "jog it a little", "jokey a little".
JERKS = {"jerk", "jerks", "jerked", "jog", "jokey", "jiggle", "wiggle", "jolt"}


def egg(text: str) -> bool:
    """The easter egg ("Jarvis, jerk it a little"), also when the speech model mishears it."""
    said = words(text)
    if "stop" in said:
        return False
    return easter.heard(text) or bool(JERKS & set(said) and {"little", "jarvis", "it"} & set(said))


def gesture(text: str) -> str | None:
    """A gesture the arm does at once, with no wait for GPT: "fist bump" or "high five"."""
    said = set(words(text))
    if "stop" in said:
        return None
    if "reset" in said or {"home", "position"} <= said or {"go", "home"} <= said:
        return "reset"  # Raphael, 4:14 PM: "reset the arm". Back to where it started
    if "fist" in said and said & {"bump", "bumps", "bum", "pump", "bomb"}:
        return "fist bump"
    if {"high", "five"} <= said:
        return "high five"
    return None


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z]+", " ", text.lower()).split()


INTENT = """You decide what a robot arm on an electronics bench does next. An engineer is \
soldering and speaks to the arm. You get one phrase at a time, written down by a speech model \
in a noisy hall, so many phrases are other people talking, or the engineer talking to someone \
else.

The arm is a third hand. It can only do these things:
grip - close the jaws on what the engineer holds between them (hold this, hold it, hold the \
screwdriver, take it, clamp, close the gripper)
release - open the jaws right where they are, because the engineer has hold of the thing \
(let go, release, open, drop it, I've got it, give it to me)
put_down - lower the thing to the bench and then open the jaws (put it down, set it down, \
on the table)
closer D - move what the jaws hold D mm towards the engineer
further D - move it D mm away from the engineer
left D - move it D mm to the engineer's left
right D - move it D mm to the engineer's right
lower D - move it D mm down
higher D - move it D mm up
stop - freeze at once (stop, hold on, don't move, freeze, careful), when that is what they \
mean. "Wait," or "Okay," that only opens a longer request is filler: read the rest
check - the engineer has finished soldering, or asks for a check: show the board to the \
camera and check its solder joints (I am done, I'm finished, that's it, check for me, is it \
OK, how do the joints look)
task - any other job for the arm, which it then works out with its cameras: grabbing, \
fetching or picking up a thing that lies on the bench ("pick up the marker"), turning, \
rotating, tilting or flipping what it holds, going to a place, getting out of the way, \
passing a thing to the engineer, tidying up, and anything playful: a fist bump, a high \
five, a wave, a nod, a dance
unable - something no small arm can do, such as soldering or answering a question
none - the phrase is not an instruction to the arm

The arm can move with or without a board in its jaws.

Answer with one line and nothing else: the action, then D for a move. You decide D, in \
mm, from what was said and what makes sense at a bench: the length itself when one is said, \
about 10 for "a touch", 40 for a plain "move it", 100 or more for "a lot" or "out of the \
way". 250 at most. If you are not sure the phrase is an instruction to the arm, answer \
none."""
SAID = {
    "grip": "hold it",
    "put_down": "put it down",
    "release": "let go",
    "none": "not for the arm",
    "unable": "the arm can't do that",
    "task": "GPT works it out",
    "check": "check the joints",
    "stop": "stop",
}
SET_DOWN = (
    "Set down what the jaws hold: lower it straight down until it rests on the bench, open the "
    "jaws fully, then lift the open jaws 80 mm. Never let it fall from the air."
)
CAN_DO = "The arm can hold a thing, let go, put it down, and move it in 10 mm steps."


def thinking() -> dict:
    """How long GPT thinks before it answers. "low" is the least gpt-6.3-astra takes, and it
    gave the same answers as the default on 12 phrases and 4 plans, about 1 s sooner each
    (20 Dec 3:53 PM). GPT_EFFORT in .env changes it, and GPT_EFFORT= leaves it to the model.
    """
    effort = os.environ.get("GPT_EFFORT", "low")
    return {"reasoning": {"effort": effort}} if effort else {}


# Raphael, 3:50 PM: "keep improving on the speed". These whole phrases mean one thing, so the
# arm acts on them without the 3 s wait for GPT. Anything else still goes to GPT, in any words.
QUICK = {
    "grip": ("hold this", "hold it", "hold that", "hold the board", "hold the component"),
    "release": ("let go", "release", "release it", "let it go"),
    "put_down": ("put it down", "put down", "put that down"),
    "closer": (
        "closer",
        "closer to me",
        "come closer",
        "towards me",
        "bring it closer",
        "bring it towards me",
        "bring the component towards me",
        "bring the component closer",
    ),
    "further": ("further", "further away", "away from me"),
    "lower": (
        "lower",
        "lower it",
        "go lower",
        "move it lower",
        "bring it down",
        "move it down",
        "bring the component down",
    ),
    "higher": (
        "higher",
        "go higher",
        "raise it",
        "move it higher",
        "bring it up",
        "move it up",
        "bring the component up",
    ),
    "left": ("to the left", "move left", "to my left", "move it left"),
    "right": ("to the right", "move right", "to my right", "move it right"),
    "check": ("check for me", "check it", "check my joints", "check the joints"),
}
FILLER = {"okay", "ok", "now", "please", "and", "so", "alright", "then", "grippy"}


def quick(text: str) -> tuple[str, int] | None:
    """The action for a phrase that is one of QUICK word for word, with a plain 40 mm move."""
    if os.environ.get("QUICK_PHRASES", "1") == "0":
        return None
    said = words(text)
    while said and said[0] in FILLER:
        said = said[1:]
    while said and said[-1] in FILLER:
        said = said[:-1]
    phrase = " ".join(said)
    return next(((action, 4) for action, phrases in QUICK.items() if phrase in phrases), None)


async def intent(text: str, gripping: bool, images=()) -> tuple[str, int] | None:
    """GPT works out what the engineer wants, in any words. None if GPT can't be reached."""
    from openai import AsyncOpenAI, OpenAIError

    model = os.environ.get("INTENT_MODEL") or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    state = "The jaws hold something." if gripping else "The jaws are open and empty."
    content = [{"type": "input_text", "text": f'{state} The phrase: "{text}"'}, *images]
    try:
        async with AsyncOpenAI(timeout=10) as openai:
            response = await openai.responses.create(
                model=model,
                instructions=INTENT,
                input=[{"role": "user", "content": content}],
                **thinking(),
            )
    except OpenAIError:
        return None
    answer = re.sub(r"[^a-z0-9_]+", " ", response.output_text.lower()).split()
    known = (*ACTIONS, "stop", "unable", "task", "check")
    action = answer[0] if answer and answer[0] in known else "none"
    millimetres = int(answer[1]) if len(answer) > 1 and answer[1].isdigit() else 40
    return action, max(1, min(round(millimetres / 10), 25))  # hold counts in 10 mm steps


PLAN = """You write a short script for a small robot arm on an electronics bench. The engineer \
asked for something in plain words. Reply with the script only, one line each. It runs as \
written, and you do not get another look, so decide now.

The lines you may write:
open()          open the jaws where they are. What they hold is let go, into the engineer's \
hand
close()         close the jaws on what is between them
go(x, y, z)     move the jaws to that point, in mm
put_down()      lower what the jaws hold to the bench, let go, and go back to the hold spot
roll(d)         turn the jaws d degrees about the line they point along, 180 at most \
either way. It turns what they hold: 180 turns it upside down
tilt(d)         tip the jaws up by d degrees, or down with a negative d, 45 at most
swing(d)        turn the whole arm about its base by d degrees, 90 at most, positive to its left
fist()          close the empty jaws into a fist, for a gesture
say("...")      one short sentence for the engineer, on the screen

The frame: x is forward from the arm's base, y is to the arm's left, z is up from the bench. \
The arm holds steady up to about 370 mm out from its base, and less when it is high: x \
100 to 370, y -300 to 300, z 10 to 300. Never send it further: fully stretched it loses \
power and falls. Asked to extend fully, go to x 360 at the height it is at. A go() past its \
reach stops at the edge. You decide how far to move. The engineer stands in front of the jaws and faces the arm, at \
the bottom edge of the picture. So "towards me" is +x, their left is -y (the picture's left) \
and their right is +y.

{picture}

To pick a thing up from the bench: open(), go() to 70 mm above its middle, go() down to \
z 15 at the same x and y, close(), go() back up to z 120, then say() what the jaws hold. The \
jaws close sideways, across the line from the arm's base to the jaws, so a long thing grips \
best when it lies along that line. If it lies across, still try, at its thinnest part. When \
the engineer already holds the thing between the jaws ("hold the screwdriver"), write only \
close(). The engineer's hands are often in the picture. That is normal: carry on. To move \
out of the way or go somewhere, one go() is enough. To turn what the jaws hold, or show \
another side of it, use roll(), tilt() or swing(). When the engineer wants what the jaws hold (give it to me, pass it, hand it over), go() \
towards them if they ask for that, then open(). To set it down on the bench, write \
put_down() alone: it lowers first and opens the jaws itself. When the jaws hold something and the engineer names a thing, take it \
that the jaws hold that thing, unless the picture clearly shows it lying on the bench.

The arm carries its own small camera on top of the jaws: a square circuit board about 35 mm \
wide with a lens in the middle and a cable. It is part of the arm. It is never the \
component, the board or the thing the engineer means, and never something to pick up or \
inspect. What the jaws hold is at their tips, past that camera, and the camera often hides \
it in the picture.

The speech model mishears in the noisy hall: "head" is nearly always "hand", so "where \
my head is" means the engineer's hand in the picture. Do what is asked. The engineer is watching, the arm is slow, and "stop" freezes it, so a \
plain request to move, turn, hold, pass or let go is safe: write the lines for it. When \
the request can't be done exactly, do the nearest thing these lines can, and add a say() \
telling what you did. Write only say("...") when the thing asked for is not in the picture, \
or when nothing here comes near what was asked. 

Fun is welcome (Raphael: "I want the arm to be fun too"). The engineer may ask for \
something silly: a fist bump, a high five, a wave, a nod, a shake of the head, a little \
dance. Never refuse these: do them with the lines you have and end with a short say() in \
character. A fist bump is a nod to the book Project Hail Mary: fist(), go() about 60 mm \
towards the engineer at the same height, go() back, open(), say("Fist my bump!"). A high \
five is the same with open jaws. A nod is tilt(-20), tilt(20), twice. A shake of the head is \
swing(20), swing(-40), swing(20). A wave is roll(60), roll(-120), roll(60). A dance mixes \
them. When the jaws hold something, do the gesture gently with it held: no fist() and no \
open().

Twelve lines at most."""
# GPT measures from the jaws in each picture, so the phone may move between runs. A fixed
# pixel-to-mm formula found the marker at 2:23 PM and missed by 60 mm at 2:35 PM, after the
# phone's stand had been nudged.
GRID = """The picture shows the bench from straight above, with a grid drawn on it in the \
arm's own mm. Each cyan line across the picture is one x, labelled like x250 at the left \
edge, the middle and the right edge. Each yellow line down the picture is one y, labelled \
like y-100 at the top, the middle and the bottom. The lines are 50 mm apart. To place a \
thing, find the two cyan lines and the two yellow lines around its middle and read between \
them: halfway between x250 and x300 is x 275. The grid is true for things lying on the \
bench. A thing held up looks further from the picture's centre than it is, by about z / 550 \
of its distance from the centre, since the phone is about 550 mm above the bench. So for \
the jaws, trust the mm you are told, not the grid. A thing that stands up from the bench, such \
as a cup or a bottle, shows its top, and the top looks further from the picture's centre than \
the thing is: the rim of a cup 100 mm tall looks about 30 mm too far. The picture's centre is \
near x 215, y 60. To drop something into a cup, aim at the middle of its bottom, which you can \
see through its opening, not at the middle of its rim."""

PICTURE = """The picture shows the bench from straight above. It is 1280 pixels wide and 720 \
high. The arm reaches in from the top edge. x grows down the picture and y grows to the \
right. On the bench a mm is about 1.4 pixels: check that against the laptop keys, which are \
19 mm apart. The jaws show in the picture, and you are told where they are in mm, so find \
them and measure from them: for a thing at pixel (u, v) and the bench spot under the jaws at \
pixel (u0, v0), x = jaws x + (v - v0) / 1.4 and y = jaws y + (u - u0) / 1.4. The phone is about \
550 mm above the bench. So when the jaws are z mm up, the spot under them is closer to the \
picture's centre than the jaws look, by z / 550 of their distance from the centre."""
NO_PICTURE = """There is no picture of the bench right now, so you cannot see where things \
are. For a request that needs you to see the bench, write only say("...") and tell the \
engineer the bench camera is off."""


async def plan(
    text: str, jpeg: bytes | None, where: list[float], gripping: bool, grid: bool = False
) -> list[str]:
    """GPT writes the whole move as a script, in one reply. The lines, as it wrote them."""
    from openai import AsyncOpenAI, OpenAIError

    model = os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    x, y, z = where
    state = "hold something" if gripping else "are open and empty"
    content: list[dict] = [
        {
            "type": "input_text",
            "text": f"The jaws {state}. They are at x {x:.0f}, y {y:.0f}, z {z:.0f} mm. "
            f'The engineer said: "{text}"',
        }
    ]
    if jpeg:
        url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
        content.append({"type": "input_image", "image_url": url, "detail": "high"})
    try:
        async with AsyncOpenAI(timeout=40) as openai:
            response = await openai.responses.create(
                model=model,
                instructions=PLAN.format(
                    picture=(GRID if grid else PICTURE) if jpeg else NO_PICTURE
                ),
                input=[{"role": "user", "content": content}],
                **thinking(),
            )
    except OpenAIError as error:
        raise Problem(f"GPT could not be reached to plan that ({type(error).__name__})")
    return [line.strip() for line in response.output_text.splitlines() if line.strip()]


async def explain(said: str, reason: str) -> str:
    """GPT turns a reason from the code into one sentence for the engineer."""
    from openai import AsyncOpenAI, OpenAIError

    model = os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    context = f'The engineer said: "{said}". ' if said else ""
    try:
        async with AsyncOpenAI(timeout=10) as openai:
            response = await openai.responses.create(
                model=model,
                instructions=EXPLAIN,
                input=f"{context}What went wrong: {reason}",
                **thinking(),
            )
        return response.output_text.strip() or reason
    except OpenAIError:
        return reason  # GPT can't be reached: show the plain reason


def ask(prompt: str) -> asyncio.Future:
    """Read one typed line without blocking the arm's connection."""
    loop = asyncio.get_running_loop()
    answer = loop.create_future()

    def read() -> None:
        try:
            text = input(prompt)
        except EOFError:
            text = ""
        try:
            loop.call_soon_threadsafe(answer.set_result, text)
        except RuntimeError:
            pass  # the app already quit

    threading.Thread(target=read, daemon=True).start()
    return answer


async def typed(screen: Screen) -> AsyncIterator[str]:
    screen.mic(False, "Mic off: typing in the terminal")
    print('\nType what the engineer says. "q" or an empty line quits.')
    while True:
        text = (await ask("\nYou: ")).strip()
        if text.lower() in ("", "q", "quit"):
            return
        screen.mic(False, "Mic off: typing in the terminal", heard=text)
        yield text


async def spoken(screen: Screen) -> AsyncIterator[str]:
    from projectx.voice import VoiceError, phrases

    print("\nSpeak close to the microphone. Ctrl+C quits.")
    try:
        async with contextlib.aclosing(phrases(say=show)) as heard:
            screen.mic(True, LISTENING)
            async for text in heard:
                print(f"\nHeard: {text}", flush=True)
                screen.mic(True, LISTENING, heard=text)
                yield text
    except VoiceError as error:
        screen.mic(False, "Mic off")
        raise Problem(f"the microphone stopped: {error}")


class App:
    def __init__(self, screen: Screen, bench: Bench, holder: Holder, spoken: bool, hand=None):
        self.screen, self.bench, self.holder, self.spoken = screen, bench, holder, spoken
        self.hand = hand  # the bench simulator's stand-in hand, with --sim-part
        self.stopped = False  # "stop" was said during the current command
        self.gpt_running = False
        self.gpt_holds = False  # GPT picked something up, so GPT also moves it and sets it down
        # Phrases said while the arm moves, each with GPT's reading of it on the way.
        self.waiting: asyncio.Queue[tuple] = asyncio.Queue()  # (phrase, reading, draft)
        self.running: asyncio.Task | None = None

    async def picture(self) -> bytes | None:
        """A frame from the bench camera: on this laptop, or in RUA (the simulator's overview)."""
        try:
            if self.bench.laptop:
                return await asyncio.to_thread(self.bench.laptop.snapshot)
            return (await self.bench.client.camera_jpeg(self.bench.overhead)).jpeg
        except Exception:
            return None  # no picture is better than no warning

    async def watch(self) -> None:
        """Keep the bench picture at the top of the page fresh."""
        while True:
            if not self.gpt_running:  # GPT reads this camera itself while it drives
                jpeg = await self.picture()
                if jpeg:  # the page shows the grid GPT reads, when there is one
                    self.screen.live(await asyncio.to_thread(draw_grid, jpeg) or jpeg)
            await asyncio.sleep(0.5)

    async def warn(self, text: str) -> None:
        print(f"\nWARNING: {text}", flush=True)
        self.screen.warn(text, await self.picture())

    async def ask_gpt(self, request: str) -> None:
        started = time.monotonic()
        self.gpt_running = True
        try:
            result = await self.bench.do(request, say=show)
        finally:
            self.gpt_running = False
            self.holder.position = None  # GPT may have moved the arm: hold reads it afresh
        print(f"\n{result.outcome.upper()} in {time.monotonic() - started:.0f} s: {result.reason}")
        if result.outcome != "succeeded":
            await self.warn(result.reason)  # already a sentence from GPT

    async def gpt_task(self, request: str) -> None:
        """GPT drives the arm itself, for a request the fixed moves don't cover."""
        try:
            await self.ask_gpt(request)
        finally:
            with contextlib.suppress(Exception):
                state = await self.bench.client.arm(self.bench.arm_name).state()
                self.gpt_holds = state.gripper_opening < 0.8
        if self.gpt_holds:
            show('the jaws are closed on what GPT picked up. Say "let go" to have it set down')
        else:
            show("back to the hold spot with open jaws")
            await self.holder.present()

    async def draft(self, text: str) -> tuple[list[str], float]:
        """GPT's script for the request, and how long GPT took to write it."""
        started = time.monotonic()
        # The top-down picture is the camera on this laptop. The arm's own camera is no map.
        jpeg = await self.picture() if self.bench.laptop else None
        # With BENCH_MARKS set, GPT gets the picture with a grid in the arm's mm drawn on it.
        gridded = await asyncio.to_thread(draw_grid, jpeg) if jpeg else None
        where, gripping = await self.holder._where(), self.holder.gripping
        lines = await plan(text, gridded or jpeg, where, gripping, grid=bool(gridded))
        return lines, time.monotonic() - started

    async def script(self, text: str, drafted: asyncio.Task | None = None) -> None:
        """GPT writes the whole move in one reply, and the arm runs it line by line.

        `drafted` is a draft() started when the phrase was heard, while GPT was still reading
        what it meant: the two answers come about 3 s sooner together than one after the other.
        """
        holder, started = self.holder, time.monotonic()
        lines, took = await (drafted or self.draft(text))
        early = f", {time.monotonic() - started:.1f} s of it after the reading" if drafted else ""
        show(f"gpt wrote {len(lines)} lines in {took:.1f} s{early}")
        holder.stopped = False
        for line in lines[:14]:
            if self.stopped:
                break
            show(f"script: {line}")
            call = re.fullmatch(r"(\w+)\((.*)\)", line)
            try:
                name = call.group(1)
                values = ast.literal_eval(f"({call.group(2)},)") if call.group(2).strip() else ()
            except (AttributeError, ValueError, SyntaxError):
                raise Problem(f"GPT wrote a line the arm can't read: {line}")
            if name == "say" and values:
                self.screen.mic(True, LISTENING, heard=f"{text}  ->  {values[0]}")
            elif name == "go" and len(values) == 3:
                went = await holder.go([float(value) for value in values])
                show(f"at x {went[0]:.0f}, y {went[1]:.0f}, z {went[2]:.0f}")
            elif name in ("roll", "tilt", "swing") and len(values) == 1:
                await holder.turn(name, float(values[0]))
                show(f"turned: {name} {float(values[0]):+.0f} degrees")
            elif name == "fist" and not values:
                if not holder.gripping:
                    await holder.fist()
            elif name == "open":  # Raphael, 2:27 PM: the jaws may let go where they are
                await holder.open_jaws()
            elif name == "put_down":
                if holder.gripping:
                    await holder.put_down()
            elif name == "close":
                if not await holder.grip():
                    await holder.open_jaws()
                    raise Problem("the jaws closed on nothing, so they opened again")
            else:
                raise Problem(f"GPT wrote a line the arm can't read: {line}")

    async def inspect(self) -> str:
        """Lift what the jaws hold towards the top-down camera, check its joints, bring it back.

        If the check says the solder side faces away, the arm turns the board over and
        looks again.
        """
        holder, back, flipped = self.holder, None, 0.0
        if holder.gripping:
            back = list(await holder._where())
            # As high as the arm can go over the hold spot. At 220 mm the check said "too far
            # for the top-down camera" (2:56 PM). CHECK_SPOT_MM="x,y,z" in .env shows the board
            # somewhere else, such as straight under the phone: no code change needed.
            x, y, top = (*(holder.spot or back)[:2], 320.0)
            if os.environ.get("CHECK_SPOT_MM"):
                x, y, top = (float(value) for value in os.environ["CHECK_SPOT_MM"].split(","))
            lifts = tuple(range(int(max(top, 160)) - 160, -1, -20))
            went = await holder.go([x, y, 160], lifts=lifts)
            show(f"showing it to the camera, {went[2]:.0f} mm up")
            await asyncio.sleep(1.5)  # the camera's frames run a little behind the arm
        try:
            verdict = await self.look()
            if back and "turn the board over" in verdict and not self.stopped:
                show(verdict)
                try:
                    flipped = await holder.flip()
                except Problem as problem:
                    show(f"could not turn the board over: {problem}")
                    return verdict
                show("turned the board over for the camera")
                await asyncio.sleep(1.5)
                verdict = await self.look()
            return verdict
        finally:
            if back and not self.stopped:
                try:  # a failed way back must not cost the engineer the verdict
                    if flipped:
                        await holder.turn("roll", -flipped)
                    await holder.go(back)
                except Problem as problem:
                    show(f"could not bring the board back down: {problem}")

    async def look(self) -> str:
        jpeg = await self.picture()
        if not jpeg:
            raise Problem("the top-down camera gave no picture, so nothing was checked")
        return await check_now(None, self.screen, photos=[jpeg], picture=self.picture)

    def for_gpt_agent(self, text: str) -> str | None:
        """The request after the wake word, if the phrase starts with it."""
        said = words(text)
        if said[:1] == [WAKE_WORD] or said[:2] == ["hey", WAKE_WORD]:
            return " ".join(said[said.index(WAKE_WORD) + 1 :])
        return None

    async def read(self, text: str) -> tuple[str, int] | None:
        """Ask GPT what the phrase means, as soon as it is heard. A stop acts at once."""
        started = time.monotonic()
        known = quick(text)
        decided = known or await intent(text, self.holder.gripping or self.gpt_holds)
        if decided:
            action, times = decided
            label = SAID.get(action) or f"{action} {times * 10} mm"
            self.screen.mic(True, LISTENING, heard=f"{text}  ->  {label}")
            if known:
                show(f"a phrase the arm knows: {label} (no wait for GPT)")
            else:
                show(f"gpt reads it as: {label} ({time.monotonic() - started:.1f} s)")
            if action == "stop":
                await self.freeze()
        return decided

    async def freeze(self) -> None:
        """Stop the arm at once and forget what was waiting."""
        self.drop_waiting()
        self.stopped = True
        await self.holder.stop()
        if self.running and self.gpt_running:
            self.running.cancel()  # the hold lane's own moves end by themselves
        show("stopped. The arm holds still")

    async def carry_out(
        self, text: str, reading: asyncio.Task | None = None, drafted: asyncio.Task | None = None
    ) -> None:
        self.stopped = False
        try:
            if egg(text):
                show(await easter.wiggle(self.holder, say=show))
                return
            if gesture(text) == "reset":  # back to the hold spot. Never lets go in the air
                started = time.monotonic()
                if self.holder.gripping and self.holder.spot:
                    await self.holder.go(list(self.holder.spot))
                else:
                    await self.holder.present()
                self.screen.mic(True, LISTENING, heard=f"{text}  ->  back to the start")
                show(f"reset: back at the hold spot ({time.monotonic() - started:.1f} s)")
                return
            if gesture(text):  # Raphael, 3:30 PM: faster. No GPT, and one move
                fist = gesture(text) == "fist bump"
                line = "Fist my bump!" if fist else "High five!"
                started = time.monotonic()
                try:
                    await self.holder.bump(fist=fist)
                except Problem:
                    if self.stopped:
                        raise
                    await self.script(text)  # from here GPT has to work the move out
                    return
                self.screen.mic(True, LISTENING, heard=f"{text}  ->  {line}")
                show(f"{gesture(text)}: {line} ({time.monotonic() - started:.1f} s)")
                return
            request = self.for_gpt_agent(text)
            gripping = self.holder.gripping
            if request is not None:
                if gripping and request:
                    await self.script(request)
                elif request:
                    await self.gpt_task(request)
                return
            decided = await reading if reading else await intent(text, gripping)
            if drafted and (decided is None or decided[0] != "task" or self.gpt_holds):
                drafted.cancel()  # GPT read it as something else: the draft isn't needed
                drafted = None
            if decided is None:  # GPT can't be reached: the few phrases the arm knows itself
                line = await self.holder.command(text)
                show(line or "ignored: GPT can't be reached, and it isn't a phrase the arm knows")
                return
            action, times = decided
            if action == "none":
                show("ignored: GPT heard no instruction for the arm")
            elif action == "unable":
                await self.warn(await explain(text, f"the arm has no way to do that. {CAN_DO}"))
            elif action == "check":
                show(await self.inspect())
            elif action == "stop":
                pass  # a stop already froze the arm in read()
            elif self.gpt_holds:  # what GPT picked up, GPT also moves and sets down
                if action == "grip":
                    show('the jaws already hold something. Say "let go" to have it set down')
                else:
                    await self.gpt_task(SET_DOWN if action == "put_down" else text)
            elif action == "task":
                await self.script(text, drafted)
            else:
                show(await self.holder.act(action, times))
                if self.hand and self.holder.gripping and not gripping:
                    self.hand.let_go()  # the jaws have it: the stand-in hand lets go
        except Problem as problem:
            self.drop_waiting()  # don't carry on blindly after a command that failed
            show(f"problem: {problem}")
            if self.stopped:
                show(f"stopped: {problem}")
            else:
                await self.warn(await explain(text, str(problem)))

    def drop_waiting(self) -> None:
        while not self.waiting.empty():
            for task in self.waiting.get_nowait()[1:]:
                if task:
                    task.cancel()

    async def listen(self, lines: AsyncIterator[str]) -> None:
        """Carry out each phrase in turn. "Stop" never waits: it freezes the arm at once."""
        waiting = self.waiting

        async def work() -> None:
            while True:
                text, reading, drafted = await waiting.get()
                self.running = asyncio.create_task(self.carry_out(text, reading, drafted))
                with contextlib.suppress(asyncio.CancelledError):
                    await self.running
                self.running = None

        worker = asyncio.create_task(work())
        try:
            async for text in lines:
                if "stop" in words(text):  # the one word that doesn't wait for GPT
                    await self.freeze()
                    continue
                if self.running:
                    show("queued until the arm finishes")
                reading = drafted = None
                if self.for_gpt_agent(text) is None and not egg(text) and not gesture(text):
                    idle = not self.running and waiting.empty() and not self.gpt_holds
                    reading = asyncio.create_task(self.read(text))
                    # With the arm at rest, GPT starts on the script too, in case it is one.
                    if idle and not quick(text) and os.environ.get("DRAFT_EARLY", "1") != "0":
                        drafted = asyncio.create_task(self.draft(text))
                waiting.put_nowait((text, reading, drafted))
            while self.running or not waiting.empty():  # no more phrases: finish what was asked
                await asyncio.sleep(0.1)
        finally:
            worker.cancel()
            if self.running:
                await self.holder.stop()
                self.running.cancel()


async def demo(options: argparse.Namespace, screen: Screen) -> int:
    record = False if options.no_record else None
    async with connect(real_arm=options.real_arm, record=record, say=show) as bench:
        hand = None
        if options.sim_part:
            from projectx.hold import bench_sim

            bench_sim.part()  # stops here when the bench simulator isn't running
            hand = bench_sim
        holder = Holder(bench.client, bench.arm_name)
        app = App(screen, bench, holder, spoken=not options.typed, hand=hand)
        if options.request:
            await app.ask_gpt(" ".join(options.request))
            return 0
        watcher = asyncio.create_task(app.watch())
        show("moving to the hold spot with open jaws")
        await app.holder.present()
        if hand:
            show("the stand-in hand puts a part in the open jaws")
            await hand.give_part(bench.client, bench.arm_name)
        print("\nSay it in your own words: hold it, let go, closer, further, left, right,")
        print('lower, higher. GPT works out what you mean. "Stop" freezes the arm at once.')
        print('Ask for anything else too, such as "grab the screwdriver": GPT writes the whole')
        print("move in one go and the arm runs it. Keep hands clear while it does.")
        try:
            await app.listen(typed(screen) if options.typed else spoken(screen))
        finally:
            watcher.cancel()
            if hand:
                hand.reset()
            if app.holder.gripping or app.gpt_holds:
                show("the jaws still grip. Take the board: the arm is going home.")
        return 0


async def start(options: argparse.Namespace) -> int:
    load_environment()
    screen = Screen(open_browser=not options.no_browser)
    print(f"The engineer's page: {screen.url}")
    try:
        return await demo(options, screen)
    except Problem as problem:
        screen.mic(False, "Mic off")
        text = await explain("", str(problem))
        print(f"\nCan't run: {problem}\nWARNING: {text}")
        screen.warn(text)
        print("The page stays open so the engineer can read it. Ctrl+C quits.")
        await asyncio.Event().wait()
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.app",
        description="Grippy: the arm holds the board while you solder, and you speak to it.",
    )
    parser.add_argument("request", nargs="*", help="one request to GPT, then quit")
    parser.add_argument("--typed", action="store_true", help="type in place of speaking")
    parser.add_argument("--no-browser", action="store_true", help="don't open the page")
    parser.add_argument(
        "--sim-part",
        action="store_true",
        help="let the bench simulator (./scripts/sim.sh bench) hand the arm a part",
    )
    parser.add_argument(
        "--real-arm",
        action="store_true",
        help="allow a real arm to move. Someone must be watching it",
    )
    parser.add_argument("--no-record", action="store_true", help="don't record the session")
    options = parser.parse_args()
    print("Grippy")
    try:
        return asyncio.run(start(options))
    except KeyboardInterrupt:
        print("\nStopped by you.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
