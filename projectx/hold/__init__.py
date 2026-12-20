"""The hold lane: the arm is the engineer's third hand. See use-case-20-dec-26.md.

Other lanes may call:

    async with hold_session() as holder:         its own connection: no GPT, no cameras
        await holder.present()                   move to the hold spot with open jaws
        line = await holder.command("lower")     one spoken command, or None if it isn't ours
        await holder.stop()                      freeze the arm at once, from any task

    holder = Holder(bench.client, bench.arm_name)     on a connection the agent lane has

command() knows: hold this, hold it, closer to me, further, lower, higher, release, put it
down, stop. A word said several times ("lower, lower, lower") is that many steps. It
returns one line for the screen. When the arm can't do it, it raises Problem (the agent
lane's) with the reason.

The arm moves a held board only inside command(), one STEP_MM step at a time and inside
the limits below. It lets go only over the bench.
"""

import json
import re
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from hebbian_rua import RobotToolCall, RobotTools, RuaClient

from projectx.agent import Problem, arm_session

# All of these are mm from the arm's base: forward, left, up. The bench is at height 0.
# The engineer sits in front of the arm and faces it, so "closer to me" is forward.
# Tune them on the real arm.
HOLD_SPOT_MM = [200, 0, 200]  # where the jaws wait for the board
STEP_MM = 10  # one "lower" or "closer to me"
# The simulated arm reaches every spot inside these limits with the hold spot's jaw angle.
FORWARD_LIMITS_MM = (200, 320)  # "further" stops at the first, "closer to me" at the second
HEIGHT_LIMITS_MM = (80, 200)  # "lower" stops at the first, "higher" at the second
PUT_DOWN_HEIGHT_MM = 60  # the jaws let go this high over the bench, and nowhere else
PUT_DOWN_STAGE_MM = 25  # the board goes down in stages, so it travels straight down

STEPS = {"closer": (1, 0), "further": (-1, 0), "lower": (0, -1), "higher": (0, 1)}
PHRASES = {
    "hold this": "grip",
    "hold it": "grip",
    "hold": "grip",
    "release": "put_down",
    "put it down": "put_down",
    "put down": "put_down",
    "closer to me": "closer",
    "closer": "closer",
    "further": "further",
    "further away": "further",
    "lower": "lower",
    "higher": "higher",
}


class Holder:
    """Holds a board at the hold spot. Needs a connected, enabled arm."""

    def __init__(self, client: RuaClient, arm_name: str):
        self.client, self.arm_name = client, arm_name
        self.robot = RobotTools(client, arm_name)
        self.gripping = False
        self.orientation: dict | None = None  # the jaw angle, kept the same for every move
        self.position: list[float] | None = None  # where we last sent the jaws, if it got there
        self.stopped = False

    async def command(self, text: str) -> str | None:
        """Carry out one spoken command. Gives a line for the screen, or None if it isn't ours."""
        words = re.sub(r"[^a-z]+", " ", text.lower()).split()
        if "stop" in words:
            await self.stop()
            return "stopped"
        repeated = len(set(words)) == 1 and words[0] in STEPS
        action = words[0] if repeated else PHRASES.get(" ".join(words))
        if action is None:
            return None
        self.stopped = False
        if action == "grip":
            if self.gripping:
                return "already holding it"
            if not await self.grip():
                await self.open_jaws()
                raise Problem("the jaws closed on nothing, so they opened again")
            return "holding it"
        if action == "put_down":
            if not self.gripping:
                return "the jaws are already open"
            await self.put_down()
            return "put down. The jaws are open at the hold spot again"
        done = 0
        try:
            for _ in range(len(words) if repeated else 1):
                if self.stopped:
                    break
                await self.step(action)
                done += 1
        except Problem:
            if not done:
                raise
        forward, _, up = await self._where()
        return (
            f"moved {done * STEP_MM} mm {action}. The jaws are {forward:.0f} mm out and "
            f"{up:.0f} mm up"
        )

    async def present(self) -> None:
        """Move to the hold spot with the jaws open, ready to take a board."""
        # A move needs a jaw angle too. Ask the arm which one it can reach at the spot.
        preview = await self._call(
            "preview_pose", {"poses": [{"pose": {"position_mm": HOLD_SPOT_MM}}]}
        )
        try:
            outcome = preview["results"][0]["answer"]["projection"]["outcome"]
            reachable, orientation = outcome["within_tolerance"], outcome["pose"]["orientation"]
        except (KeyError, IndexError, TypeError):
            raise Problem(f"could not check the hold spot: {json.dumps(preview)[:200]}")
        if not reachable:
            raise Problem(
                f"the arm can't reach the hold spot {HOLD_SPOT_MM}: {outcome.get('reason')}"
            )
        self.orientation = orientation
        await self._move(
            "go to the hold spot with open jaws", list(HOLD_SPOT_MM), gripper_opening=1.0
        )
        self.gripping = False

    async def grip(self) -> bool:
        """Close the jaws. True if they stopped on something, False if they closed fully.

        True doesn't prove the board sits well. The engineer checks that by letting go.
        """
        report = await self._job("close the jaws on the board", [{"gripper_opening": 0.0}])
        gripper = (_last_record(report).get("completion") or {}).get("gripper") or {}
        self.gripping = gripper.get("kind") == "stopped_short"
        return self.gripping

    async def step(self, direction: str) -> None:
        """Move the jaws one step: closer (to the engineer), further, lower or higher."""
        forward, up = STEPS[direction]
        x, y, z = await self._where()
        target = [x + forward * STEP_MM, y, z + up * STEP_MM]
        (low, high), value, what = (
            (FORWARD_LIMITS_MM, target[0], "in front of its base")
            if forward
            else (HEIGHT_LIMITS_MM, target[2], "above the bench")
        )
        # A step back towards the limits is always allowed, wherever a stop left the arm.
        if (forward + up > 0 and value > high) or (forward + up < 0 and value < low):
            raise Problem(
                f"the arm won't go any {direction}. Its limits are {low} to {high} mm {what}"
            )
        await self._move(f"move one step {direction}", target)

    async def put_down(self) -> None:
        """Lower the board to the bench, let go, and come back up with open jaws."""
        if self.orientation is None:
            raise Problem("call present() first, so the arm has a jaw angle to keep")
        x, y, z = await self._where()
        heights = []
        while z - PUT_DOWN_STAGE_MM > PUT_DOWN_HEIGHT_MM:
            z -= PUT_DOWN_STAGE_MM
            heights.append(z)
        stages = [
            {"goal": {"position_mm": [x, y, height], "orientation": self.orientation}}
            for height in [*heights, PUT_DOWN_HEIGHT_MM]
        ]
        self.position = None  # not known again until the move finishes
        await self._job("lower the board to the bench", stages)
        self.position = [x, y, PUT_DOWN_HEIGHT_MM]
        await self.open_jaws()
        await self.present()

    async def open_jaws(self) -> None:
        """Open the jaws where they are. A held board falls, so use put_down() for one."""
        await self._job("open the jaws", [{"gripper_opening": 1.0}])
        self.gripping = False

    async def stop(self) -> None:
        """Freeze the arm where it is, at once. The jaws keep their grip."""
        self.stopped = True
        self.position = None
        await self.client.arm(self.arm_name).stop()

    async def _where(self) -> list[float]:
        if self.position is None:  # after a stop or a failed move: ask the arm
            tool = (await self.client.arm(self.arm_name).state()).tool
            self.position = [round(value * 1000, 1) for value in tool.position]
        return self.position

    async def _move(self, purpose: str, target: list[float], **more) -> None:
        if self.orientation is None:
            raise Problem("call present() first, so the arm has a jaw angle to keep")
        goal = {"position_mm": target, "orientation": self.orientation}
        self.position = None  # not known again until the move finishes
        await self._job(purpose, [{"goal": goal, **more}])
        self.position = target

    async def _job(self, purpose: str, steps: list[dict]) -> dict:
        return await self._call("run_job", {"purpose": purpose, "steps": steps}, purpose)

    async def _call(self, tool: str, arguments: dict, purpose: str = "check the hold spot") -> dict:
        observation = await self.robot.observe()
        [result] = await self.robot.execute(
            [RobotToolCall("hold", tool, arguments)], expected_revisions=observation.revisions
        )
        try:
            report = json.loads(result.text)
        except ValueError:
            raise Problem(f"could not {purpose}: {result.text[:200]}")
        if result.is_error:
            if self.stopped:
                raise Problem(f"stopped before the arm could {purpose}")
            raise Problem(f"could not {purpose}: {_why(report)}")
        return report


def _last_record(report: dict) -> dict:
    records = [entry for step in report.get("steps") or [] for entry in step]
    return (records[-1].get("record") or {}) if records else {}


def _why(report: dict) -> str:
    """One line on how a job ended, for the screen."""
    record = _last_record(report)
    completion = record.get("completion") or {}
    parts = [
        (report.get("phase") or {}).get("state"),
        completion.get("outcome"),
        (record.get("pose_limited") or {}).get("advice") or completion.get("detail"),
    ]
    return "; ".join(str(part) for part in parts if part) or json.dumps(report)[:200]


@asynccontextmanager
async def hold_session(
    *, real_arm: bool = False, record: bool | None = None, say: Callable[[str], None] = print
) -> AsyncGenerator[Holder]:
    """Connect to the arm and enable it. On the way out, the arm goes home and powers off.

    A real arm needs real_arm=True. It needs no OpenAI key and no cameras.
    """
    async with arm_session(real_arm=real_arm, record=record, say=say) as (client, arm_name):
        yield Holder(client, arm_name)
