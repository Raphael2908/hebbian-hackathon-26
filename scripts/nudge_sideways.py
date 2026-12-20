"""Move the arm's jaws sideways (left is positive) by some mm, and back again if asked.

This is the script that first moved the real arm, on 20 Dec. Keep it as a worked example
of a careful move: read the pose, preview the target, move slowly, read the result back.

    uv run scripts/nudge_sideways.py 10 --preview-only                       the simulator, moving nothing
    ./scripts/real_arm.sh uv run scripts/nudge_sideways.py 10 --preview-only  the real arm, moving nothing
    ./scripts/real_arm.sh uv run scripts/nudge_sideways.py 50 --back --real-arm

The arm has 5 joints, so it can't slide sideways with the jaws pointing the same way. It
turns about its base, and the jaws' direction turns with it. On the way out it parks.
"""

import argparse
import asyncio
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hebbian_rua import RobotToolCall, RobotTools  # noqa: E402

from projectx.agent import Problem, arm_session  # noqa: E402

SPEED = 20  # degrees a second at most: slow enough to watch


async def call(robot: RobotTools, tool: str, arguments: dict):
    observation = await robot.observe()
    [result] = await robot.execute(
        [RobotToolCall("nudge", tool, arguments)], expected_revisions=observation.revisions
    )
    return result


async def arm_now(robot: RobotTools) -> dict:
    """The arm's state as the model tools give it: mm, degrees and the jaws' direction."""
    text = (await robot.observe()).text
    return json.loads(text[text.index("{") : text.rindex("}") + 1])["arms"][0]


async def nudge(options: argparse.Namespace) -> None:
    plan: dict = {}

    async def preview(client) -> None:
        robot = RobotTools(client, await client.resolve_arm_name())
        state = await arm_now(robot)
        px, py, pz = state["tool"]["position_mm"]
        ax, ay, az = state["tool"]["orientation"]["approach"]
        yaw = state["tool"]["orientation"]["jaw_yaw_degrees"]
        ox, oy, _ = state["fixed_joint_origins"][0]["origin_mm"]  # the base joint's axis
        target = [px, round(py + options.mm, 1), pz]
        turn = math.atan2(target[1] - oy, target[0] - ox) - math.atan2(py - oy, px - ox)
        c, s = math.cos(turn), math.sin(turn)
        out = {
            "position_mm": target,
            "orientation": {
                "approach": [round(c * ax - s * ay, 5), round(s * ax + c * ay, 5), az],
                "jaw_yaw_degrees": yaw,
            },
        }
        back = {
            "position_mm": [px, py, pz],
            "orientation": {"approach": [ax, ay, az], "jaw_yaw_degrees": yaw},
        }
        print(f"now:    {[px, py, pz]} mm, mode {state['mode']}")
        print(f"target: {target} mm. The jaws' direction turns {math.degrees(turn):.1f} degrees")
        result = await call(robot, "preview_pose", {"poses": [{"pose": out}, {"pose": back}]})
        for label, answer in zip(("out", "back"), json.loads(result.text)["results"], strict=True):
            outcome = answer["answer"].get("projection", {}).get("outcome", {})
            if not outcome.get("within_tolerance"):
                raise Problem(f"the arm can't reach the {label} pose: {outcome.get('reason')}")
            print(f"preview {label}: reachable. Joints {outcome['pose'].get('joints_degrees')}")
        if options.preview_only:
            raise Problem("preview only, so nothing moved")
        plan.update(start=[px, py, pz], moves=[("out", out)] + ([("back", back)] * options.back))

    async with arm_session(real_arm=options.real_arm, record=False, before_enable=preview) as (
        client,
        arm_name,
    ):
        robot = RobotTools(client, arm_name)
        for label, goal in plan["moves"]:
            step = {"goal": goal, "max_joint_speed_degrees_per_second": SPEED}
            result = await call(robot, "run_job", {"purpose": f"nudge {label}", "steps": [step]})
            report = json.loads(result.text)
            print(f"{label}: {report['phase']['state']}", "(PROBLEM)" if result.is_error else "")
            if result.is_error:
                print(json.dumps(report)[:500])
                return
            await asyncio.sleep(1.0)
            measured = [
                round(v * 1000, 1) for v in (await client.arm(arm_name).state()).tool.position
            ]
            change = [round(a - b, 1) for a, b in zip(measured, plan["start"], strict=True)]
            print(f"   measured {measured} mm. From the start: {change} mm")
            await asyncio.sleep(options.hold)


def main() -> int:
    parser = argparse.ArgumentParser(description="Move the jaws sideways by some mm.")
    parser.add_argument("mm", type=float, help="how far. Positive is to the arm's left")
    parser.add_argument("--back", action="store_true", help="then move back to the start")
    parser.add_argument("--hold", type=float, default=4.0, help="seconds to wait after each move")
    parser.add_argument("--preview-only", action="store_true", help="check it, move nothing")
    parser.add_argument("--real-arm", action="store_true", help="allow a real arm to move")
    try:
        asyncio.run(nudge(parser.parse_args()))
    except Problem as problem:
        print(f"stopped: {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
