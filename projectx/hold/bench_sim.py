"""The engineer's side of the hold, for the bench simulator (./scripts/sim.sh bench).

The simulator has no person, so a stand-in hand puts the part in the jaws and lets go,
and a steady push stands in for the iron. scripts/sim_bench.py is the other end of this.
"""

import asyncio
import json
import os
import time
from pathlib import Path

from hebbian_rua import RuaClient

from projectx.agent import Problem

SIM_DIR = Path(os.environ.get("SIM_DIR", "/tmp/projectx-sim"))
# The arm's tool point sits against the fixed jaw, not midway between the jaws. The part
# (20 mm wide) goes this far from it, along the line the jaws close on.
PART_OFFSET_MM = -11.0


def part() -> dict:
    """Where the part is now: position_mm, quaternion_wxyz, in_hand, pushed."""
    try:
        return json.loads((SIM_DIR / "part.json").read_text())
    except (OSError, ValueError):
        raise Problem("the bench simulator isn't running. Start it with: ./scripts/sim.sh bench")


def _send(**command) -> None:
    part()  # stops here when the bench simulator isn't running
    target = SIM_DIR / "command.json"
    scratch = SIM_DIR / "command.tmp"
    scratch.write_text(json.dumps(command))
    scratch.replace(target)
    deadline = time.monotonic() + 5
    while target.exists():
        if time.monotonic() > deadline:
            raise Problem("the bench simulator didn't take the command. Is it still running?")
        time.sleep(0.05)


async def give_part(client: RuaClient, arm_name: str) -> None:
    """The hand carries the part into the open jaws and keeps holding it there."""
    tool = (await client.arm(arm_name).state()).tool
    x, y, z, w = tool.quaternion
    closing_line = [1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)]
    spot = [
        position * 1000 + PART_OFFSET_MM * along
        for position, along in zip(tool.position, closing_line, strict=True)
    ]
    _send(do="give", position_mm=spot, quaternion_wxyz=[w, x, y, z])
    await asyncio.sleep(1.0)


def let_go() -> None:
    """The hand lets go of the part, as the engineer does once the jaws grip."""
    _send(do="let_go")


def push(force_newtons: list[float], seconds: float) -> None:
    """A steady push on the part, like pressing on it with the iron."""
    _send(do="push", force_newtons=force_newtons, seconds=seconds)


def reset() -> None:
    """Put the part back on its holder."""
    _send(do="reset")


def distance_mm(before: dict, after: dict) -> float:
    return (
        sum((a - b) ** 2 for a, b in zip(after["position_mm"], before["position_mm"], strict=True))
        ** 0.5
    )


async def measure_hold(say) -> bool:
    """Let go of a gripped part and measure the hold. True when the arm held it throughout."""
    gripped = part()
    let_go()
    await asyncio.sleep(2.0)
    if distance_mm(gripped, part()) > 15:
        say("FAIL: the part fell when the hand let go.")
        return False
    say("the hand let go and the jaws kept the part")
    start = part()
    drift = 0.0
    for _ in range(10):
        await asyncio.sleep(1.0)
        drift = max(drift, distance_mm(start, part()))
    say(f"held still for 10 s: it moved {drift:.2f} mm at most")
    held = drift < 2
    for label, force in (("down", [0, 0, -1]), ("sideways", [0, 1, 0])):
        rest = part()
        push(force, 2.0)
        await asyncio.sleep(1.5)
        moved = distance_mm(rest, part())
        await asyncio.sleep(1.5)
        after = distance_mm(rest, part())
        say(f"a 1 N push {label}: moved {moved:.2f} mm, then rested {after:.2f} mm away")
        held = held and after < 5
    if not held:
        say("FAIL: the part moved too far in the jaws.")
    return held
