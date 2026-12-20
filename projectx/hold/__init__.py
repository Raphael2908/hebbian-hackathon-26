"""The hold lane: the arm is a third hand. It holds a part still while the engineer solders.

Other lanes may call:

    async with hold_session() as holder:     its own connection: no GPT, no cameras
        await holder.present()               move to the hold spot with open jaws
        gripped = await holder.grip()        close the jaws. False if they closed on nothing
        await holder.release()               open the jaws

    holder = Holder(bench.client, bench.arm_name)     on a connection the agent lane has

A move that doesn't finish raises Problem (the agent lane's). The arm moves only inside
present() and when the session ends. It never moves while it holds a part.
"""

import json
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from hebbian_rua import RobotToolCall, RobotTools, RuaClient

from projectx.agent import Problem, arm_session

# Where the jaws wait for the part: mm from the arm's base, [forward, left, up].
# The arm picks the jaw angle it can reach there. Tune this on the real arm.
HOLD_SPOT_MM = [200, 0, 200]


class Holder:
    """Holds a part at the hold spot. Needs a connected, enabled arm."""

    def __init__(self, client: RuaClient, arm_name: str):
        self.client, self.arm_name = client, arm_name
        self.robot = RobotTools(client, arm_name)
        self.gripping = False

    async def present(self) -> None:
        """Move to the hold spot with the jaws open, ready to take a part."""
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
        goal = {"position_mm": HOLD_SPOT_MM, "orientation": orientation}
        await self._job(
            "go to the hold spot with open jaws", [{"goal": goal, "gripper_opening": 1.0}]
        )
        self.gripping = False

    async def grip(self) -> bool:
        """Close the jaws. True if they stopped on something, False if they closed fully.

        True doesn't prove the part sits well. The engineer checks that by letting go.
        """
        report = await self._job("close the jaws on the part", [{"gripper_opening": 0.0}])
        gripper = (_last_record(report).get("completion") or {}).get("gripper") or {}
        self.gripping = gripper.get("kind") == "stopped_short"
        return self.gripping

    async def release(self) -> None:
        """Open the jaws. The part falls unless someone holds it."""
        await self._job("open the jaws", [{"gripper_opening": 1.0}])
        self.gripping = False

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
