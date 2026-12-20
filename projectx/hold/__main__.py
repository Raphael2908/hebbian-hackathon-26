"""The arm as the engineer's third hand: it holds a board while you solder it.

uv run python -m projectx.hold                type what the engineer would say
uv run python -m projectx.hold --voice        say the commands, don't type them
uv run python -m projectx.hold --sim-part     the bench simulator plays the engineer, and measures
uv run python -m projectx.hold --real-arm     the same as the first, on the real arm. Someone must watch it
uv run python -m projectx.hold --jaws-only    only open and close the jaws. Try this first on a real arm

The commands: hold this, closer to me, further, lower, higher, release, put it down, stop.
"""

import argparse
import asyncio
import contextlib
import re
import sys
import threading

from projectx.agent import Problem
from projectx.hold import STEP_MM, Holder, bench_sim, hold_session
from projectx.voice import VoiceError, phrases


def show(line: str) -> None:
    print(f"    {line}", flush=True)


def ask() -> asyncio.Future:
    """Read one typed line without blocking the arm, so "stop" gets through mid-move."""
    loop = asyncio.get_running_loop()
    answer = loop.create_future()

    def read() -> None:
        try:
            text = input()
        except EOFError:
            text = "q"
        try:
            loop.call_soon_threadsafe(answer.set_result, text)
        except RuntimeError:
            pass  # the program already quit

    threading.Thread(target=read, daemon=True).start()
    return answer


async def obey(holder: Holder, text: str, prompt: str = "> ") -> None:
    try:
        line = await holder.command(text)
    except Problem as problem:
        line = f"can't: {problem}"
    print(f"\r    {line or 'not a hold command: ' + text}\n{prompt}", end="", flush=True)


async def by_hand(holder: Holder) -> int:
    print("\nType what the engineer would say, then Enter. Keep fingers out of the jaws.")
    print("  hold this | closer to me | further | lower | higher | release | stop | q to quit")
    print("> ", end="", flush=True)
    moving: asyncio.Task | None = None
    typed = ask()
    while True:
        await asyncio.wait({typed, *([moving] if moving else [])}, return_when="FIRST_COMPLETED")
        if moving and moving.done():
            moving = None
        if not typed.done():
            continue
        text = typed.result().strip()
        if text.lower() in ("q", "quit"):
            if moving:
                await holder.stop()
                await moving
            return 0
        typed = ask()
        if "stop" in text.lower() or moving is None:
            task = asyncio.create_task(obey(holder, text))
            moving = moving or task
            if task is not moving:
                await task  # a stop, sent while the arm moves
        elif text:
            print('    the arm is still moving. Type "stop" to freeze it.\n> ', end="", flush=True)


async def by_voice(holder: Holder) -> int:
    """Spoken commands. One said while the arm moves waits its turn. "Stop" never waits."""
    print("\nSay it close to the microphone. Keep fingers out of the jaws. Ctrl+C quits.")
    print("  hold this | closer to me | further | lower | higher | release | stop")
    waiting: asyncio.Queue[str] = asyncio.Queue()

    async def work() -> None:
        while True:
            await obey(holder, await waiting.get(), prompt="")
            waiting.task_done()

    worker = asyncio.create_task(work())
    try:
        async with contextlib.aclosing(phrases(say=show)) as heard:
            async for text in heard:
                print(f'heard: "{text}"', flush=True)
                if "stop" not in re.sub(r"[^a-z]+", " ", text.lower()).split():
                    waiting.put_nowait(text)
                    continue
                while not waiting.empty():  # a stop also drops what was waiting
                    waiting.get_nowait()
                    waiting.task_done()
                await obey(holder, text, prompt="")
        await waiting.join()  # a recording ran out: finish what it asked for
    finally:
        worker.cancel()
    return 0


async def jaws_only(holder: Holder) -> int:
    """Open, close and open the jaws where the arm stands. The arm itself doesn't move."""
    show("opening the jaws")
    await holder.open_jaws()
    show("closing the jaws")
    gripped = await holder.grip()
    show("they stopped on something" if gripped else "they closed all the way")
    show("opening the jaws again")
    await holder.open_jaws()
    print("\nThe jaws open and close. Next the arm goes home and powers off.")
    return 0


async def by_simulator(holder: Holder) -> int:
    def moved_mm(before: dict) -> list[float]:
        now = bench_sim.part()["position_mm"]
        return [round(a - b, 1) for a, b in zip(now, before["position_mm"], strict=True)]

    passed = True

    def check(ok: bool, line: str) -> None:
        nonlocal passed
        passed = passed and ok
        show(("" if ok else "FAIL: ") + line)

    show("the stand-in hand puts the part in the jaws")
    await bench_sim.give_part(holder.client, holder.arm_name)
    try:
        show(f'"hold this": {await holder.command("hold this")}')
        check(await bench_sim.measure_hold(show), "the hold at rest and under a push")

        before = bench_sim.part()
        await holder.command("lower, lower, lower")
        await holder.command("closer to me")
        await asyncio.sleep(0.6)
        forward, _, up = moved_mm(before)
        check(
            abs(forward - STEP_MM) < 3 and abs(up + 3 * STEP_MM) < 3,
            f'"lower, lower, lower" and "closer to me": the part moved {-up} mm down '
            f"and {forward} mm closer",
        )

        lowering = asyncio.create_task(holder.command("put it down"))
        await asyncio.sleep(0.5)
        await holder.command("stop")
        try:
            await lowering
            stopped = False
        except Problem:
            stopped = True
        await asyncio.sleep(1.0)
        jaws = {"position_mm": await holder._where()}
        check(
            stopped and holder.gripping and bench_sim.distance_mm(jaws, bench_sim.part()) < 25,
            '"stop" in the middle of "put it down": the arm froze with the part in its jaws',
        )

        show(f'"put it down": {await holder.command("put it down")}')
        await asyncio.sleep(1.0)
        height = bench_sim.part()["position_mm"][2]
        check(
            not holder.gripping and height < 45,
            f"the part is on the bench (its centre is {height:.0f} mm up) and the jaws are open",
        )
    finally:
        bench_sim.reset()
    print("\nPASS: the simulated arm holds, steps, stops and puts down." if passed else "\nFAIL.")
    return 0 if passed else 1


async def hold(options: argparse.Namespace) -> int:
    if options.sim_part:
        bench_sim.part()  # stops here when the bench simulator isn't running
    record = False if options.no_record else None
    async with hold_session(real_arm=options.real_arm, record=record, say=show) as holder:
        if options.jaws_only:
            return await jaws_only(holder)
        show("moving to the hold spot with open jaws")
        await holder.present()
        try:
            if options.voice:
                return await by_voice(holder)
            return await (by_simulator(holder) if options.sim_part else by_hand(holder))
        finally:
            if holder.gripping:
                show("the jaws still grip. Take the board: the arm is going home.")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.hold",
        description="The arm holds a board while you solder it.",
    )
    parser.add_argument(
        "--sim-part",
        action="store_true",
        help="let the bench simulator (./scripts/sim.sh bench) hand over the part and measure",
    )
    parser.add_argument(
        "--real-arm",
        action="store_true",
        help="allow a real arm to move. Someone must be watching it",
    )
    parser.add_argument(
        "--jaws-only",
        action="store_true",
        help="only open and close the jaws where the arm stands, then send it home",
    )
    parser.add_argument(
        "--voice",
        action="store_true",
        help="take the commands from the microphone. Needs OPENAI_API_KEY",
    )
    parser.add_argument("--no-record", action="store_true", help="don't record the session")
    options = parser.parse_args()
    if options.sim_part and options.real_arm:
        parser.error("--sim-part is for the simulator only")
    if options.voice and (options.sim_part or options.jaws_only):
        parser.error("--voice goes with neither --sim-part nor --jaws-only")
    try:
        return asyncio.run(hold(options))
    except (Problem, VoiceError) as problem:
        print(f"\nCan't run: {problem}")
        return 1
    except KeyboardInterrupt:
        print("\nStopped by you.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
