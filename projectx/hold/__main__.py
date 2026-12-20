"""The arm as a third hand: it holds a part still while you solder it.

uv run python -m projectx.hold                you put the part in the jaws. Enter grips and releases
uv run python -m projectx.hold --sim-part     the bench simulator stands in for you, and measures the hold
uv run python -m projectx.hold --real-arm     the same, on the real arm. Someone must watch it
"""

import argparse
import asyncio
import sys

from projectx.agent import Problem
from projectx.hold import Holder, bench_sim, hold_session


def show(line: str) -> None:
    print(f"    {line}", flush=True)


async def ask(prompt: str) -> str:
    try:
        return (await asyncio.to_thread(input, prompt)).strip().lower()
    except EOFError:
        return "q"


async def by_hand(holder: Holder) -> int:
    while True:
        print("\nPut the part between the jaws and keep your fingers out of them.")
        if await ask("Press Enter to grip it, or type q to quit: "):
            return 0
        if not await holder.grip():
            show("the jaws closed on nothing. Opening them again.")
            await holder.release()
            continue
        show("gripped. Let go and check it sits firmly.")
        print("\nThe arm now stays still. Solder away.")
        await ask("When you're done, take hold of the part and press Enter to release it: ")
        await holder.release()
        show("released")


async def by_simulator(holder: Holder) -> int:
    show("the stand-in hand puts the part in the jaws")
    await bench_sim.give_part(holder.client, holder.arm_name)
    try:
        if not await holder.grip():
            show("FAIL: the jaws closed on nothing.")
            return 1
        show("gripped")
        held = await bench_sim.measure_hold(show)
        before = bench_sim.part()
        await holder.release()
        await asyncio.sleep(1.5)
        fell = bench_sim.distance_mm(before, bench_sim.part()) > 15
        show("released: the part fell from the open jaws" if fell else "FAIL: the part stuck")
    finally:
        bench_sim.reset()
    passed = held and fell
    print("\nPASS: the simulated arm holds the part." if passed else "\nFAIL. See above.")
    return 0 if passed else 1


async def hold(options: argparse.Namespace) -> int:
    if options.sim_part:
        bench_sim.part()  # stops here when the bench simulator isn't running
    record = False if options.no_record else None
    async with hold_session(real_arm=options.real_arm, record=record, say=show) as holder:
        show("moving to the hold spot with open jaws")
        await holder.present()
        try:
            return await (by_simulator(holder) if options.sim_part else by_hand(holder))
        finally:
            if holder.gripping:
                show("the jaws still grip. Take the part: the arm is going home.")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.hold",
        description="The arm holds a part still while you solder it.",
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
    parser.add_argument("--no-record", action="store_true", help="don't record the session")
    options = parser.parse_args()
    if options.sim_part and options.real_arm:
        parser.error("--sim-part is for the simulator only")
    try:
        return asyncio.run(hold(options))
    except Problem as problem:
        print(f"\nCan't run: {problem}")
        return 1
    except KeyboardInterrupt:
        print("\nStopped by you.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
