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
import math
import re
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from hebbian_rua import RobotToolCall, RobotTools, RuaClient

from projectx.agent import Problem, arm_session

# All of these are mm from the arm's base: forward, left, up. The bench is at height 0.
# The engineer sits in front of the arm and faces it, so "closer to me" is forward.
# Tune them on the real arm.
HOLD_HEIGHT_MM = 160  # how high the jaws wait for the board
HOLD_REACH_MM = (200, 220, 240, 260, 280, 300)  # how far out they may wait. Nearest wins
# Degrees a second at most, for every joint. RUA's own top is 143. Everything ran at 30 until
# 3:55 PM on 20 Dec (Raphael: "keep improving on the speed"); the fist bump ran at 60 on the
# real arm at 3:33 PM.
SPEED = 40  # with something in the jaws
FREE_SPEED = 60  # with the jaws empty
STEP_MM = 10  # one "lower" or "closer to me"
# The simulated arm reaches every spot inside these limits with the hold spot's jaw angle.
# Raphael, 20 Dec 2:39 PM: fewer fences. These are only an outer fence now. What stops a
# move is the arm itself: every pose is asked of it first.
# 2:56 PM: "fully extended" went 20 mm and hit the old 360 mm fence, so the fence moved out
# to 460 mm. 3:02 PM: "fully extend the arm" then sent the real arm to 450 mm out. It lost
# its controller there ("No fresh feedback"), faulted and fell to the bench. RUA said it
# could reach that point: reachable is not the same as able to hold. So the limit that counts
# is MOST_STRETCH_MM below, set to the furthest the real arm has held.
FORWARD_LIMITS_MM = (100, 370)  # "further" stops at the first, "closer to me" at the second
HEIGHT_LIMITS_MM = (20, 320)  # "lower" stops at the first, "higher" at the second
FIST = 0.4  # how far the jaws close for a fist bump: 0 is shut, 1 is open. See bump()
SHOULDER_MM = (40, 115)  # about where the shoulder joint is: forward of the base, above the bench
# How far the jaws may be from the shoulder. The arm is about 420 mm long when straight. It
# held a component at 360 mm out and 220 mm up (337 mm from the shoulder) at 2:56 PM.
MOST_STRETCH_MM = 330
PUT_DOWN_HEIGHT_MM = 60  # the jaws let go this high over the bench, and nowhere else
PUT_DOWN_STAGE_MM = 25  # the board goes down in stages, so it travels straight down

# The engineer stands in front of the jaws and faces the arm (Raphael, 20 Dec 2:53 PM, after
# the station was reset). So "closer to me" is away from the base, and their left is the
# arm's right, -y. Before that they stood behind the base, and these were the other way round.
STEPS = {"closer": (1, 0), "further": (-1, 0), "lower": (0, -1), "higher": (0, 1)}
SIDEWAYS = {"left": -1, "right": 1}
ACTIONS = ("grip", "release", "put_down", *STEPS, *SIDEWAYS)  # what act() can do
# turn() moves one joint: which one, the most one call may turn it in degrees, and the sign
# that makes a positive swing go to the arm's left and a positive tilt go up. Read off the
# real arm on 20 Dec: at y -197 mm the base joint read +39, and the three pitch joints add up
# to how far the jaws point below level. A roll of +90 ran at 2:41 PM.
JOINTS = {"swing": (0, 90, -1), "tilt": (3, 45, -1), "roll": (4, 180, 1)}
# Where go() may send the jaws, in mm: forward of the base, to its left, above the bench.
REACH_LIMITS_MM = ((100, 370), (-320, 320), (10, 320))
# The few phrases the arm knows with no GPT: for typing, and for when GPT can't be reached.
# The app doesn't lean on these. It asks GPT what the engineer means, in any words.
PHRASES = {
    "hold this": "grip",
    "hold it": "grip",
    "hold": "grip",
    "release": "release",
    "let go": "release",
    "put it down": "put_down",
    "put down": "put_down",
    "closer to me": "closer",
    "closer": "closer",
    "further": "further",
    "further away": "further",
    "lower": "lower",
    "higher": "higher",
}
FILLERS = set("ok okay please now so and then just a bit little more".split())


def understand(text: str) -> tuple[str | None, int]:
    """Which action the words ask for, and how many times. (None, 0) if they aren't ours."""
    words = re.sub(r"[^a-z]+", " ", text.lower()).split()
    if "stop" in words:
        return "stop", 1
    while words and words[0] in FILLERS:
        words.pop(0)
    while words and words[-1] in FILLERS:
        words.pop()
    if not words:
        return None, 0
    action = PHRASES.get(words[0])
    if len(set(words)) == 1 and action in STEPS:
        return action, len(words)  # "lower, lower, lower" or "down, down"
    action = PHRASES.get(" ".join(words))
    return (action, 1) if action else (None, 0)


class Holder:
    """Holds a board at the hold spot. Needs a connected, enabled arm."""

    def __init__(self, client: RuaClient, arm_name: str):
        self.client, self.arm_name = client, arm_name
        self.robot = RobotTools(client, arm_name)
        self.gripping = False
        self.orientation: dict | None = None  # the jaw angle, kept the same for every move
        self.spot: list[float] | None = None  # the hold spot, once the arm has picked it
        self.spot_angle: dict | None = None  # the jaw angle that goes with the hold spot
        self.let_go_height = PUT_DOWN_HEIGHT_MM  # lower after a thing was picked up off the bench
        self.position: list[float] | None = None  # where we last sent the jaws, if it got there
        self.stopped = False
        self.turned: list[float] | None = None  # the joints the last turn() sent
        self.bumped: tuple | None = None  # where the last bump() was, and its checked poses

    async def command(self, text: str) -> str | None:
        """Carry out one typed or spoken command, from the few phrases the arm knows itself.

        Gives a line for the screen, or None if the words aren't among them.
        """
        action, times = understand(text)
        if action == "stop":
            await self.stop()
            return "stopped"
        if action is None:
            return None
        return await self.act(action, times)

    async def act(self, action: str, times: int = 1) -> str:
        """Do one of ACTIONS: grip, put_down, closer, further, lower or higher.

        `times` is the number of 10 mm steps for a move. Gives a line for the screen.
        This is what a caller uses once GPT has worked out what the engineer wants.
        """
        if action not in ACTIONS:
            raise Problem(f"the arm has no action called {action}")
        self.stopped = False
        if action in SIDEWAYS:
            x, y, z = await self._where()
            asked = SIDEWAYS[action] * STEP_MM * max(1, times)
            for part in (1, 0.8, 0.6, 0.4, 0.2):  # as far as the arm can of what was asked
                try:
                    went = await self.go([x, y + asked * part, z])
                    return f"moved {abs(went[1] - y):.0f} mm to the {action}"
                except Problem:
                    if self.stopped or part == 0.2:
                        raise
        if action == "grip":
            if self.gripping:  # still? The engineer may have pulled the thing out
                if await self.grip():
                    return "already holding it"
                await self.open_jaws()
                return "the jaws were empty, so they opened. Hold it between them and say it again"
            if not await self.grip():
                await self.open_jaws()
                raise Problem("the jaws closed on nothing, so they opened again")
            return "holding it"
        if action == "release":  # Raphael, 20 Dec 2:27 PM: the engineer has hold of it
            await self.open_jaws()
            return "let go. The jaws are open"
        if action == "put_down":
            if not self.gripping:
                return "the jaws are already open"
            await self.put_down()
            return "put down. The jaws are open at the hold spot again"
        moved = await self.step(action, times)
        forward, _, up = await self._where()
        return (
            f"moved {moved:.0f} mm {action}. The jaws are {forward:.0f} mm out and {up:.0f} mm up"
        )

    async def present(self) -> None:
        """Move to the hold spot with the jaws open, ready to take a board."""
        if self.spot is None:
            self.spot = await self.find_spot()
            self.spot_angle = self.orientation
        self.orientation = self.spot_angle  # a go() or a re-read may have changed it
        self.let_go_height = PUT_DOWN_HEIGHT_MM
        try:
            await self._move(
                "go to the hold spot with open jaws", list(self.spot), gripper_opening=1.0
            )
        except Problem:
            if self.stopped:
                raise
            # After a tilt or a roll the arm said it can't reach the spot at the spot's jaw
            # angle (simulator rehearsal, 20 Dec 2:59 PM). Go there at an angle it can hold.
            await self.go(list(self.spot))
            await self.open_jaws()
        self.gripping = False

    async def find_spot(self) -> list[float]:
        """Pick the hold spot and the jaw angle to keep. It only asks the arm. Nothing moves.

        The spot is the nearest one from which the arm can also lower the board straight
        down to where it lets go. The simulator and the real arm give different answers:
        the real arm keeps its jaws almost level, so it has to hold further out.
        """
        spots = [[reach, 0, HOLD_HEIGHT_MM] for reach in HOLD_REACH_MM]
        angles = await self._reach([{"position_mm": spot} for spot in spots])
        columns = [
            [
                {"position_mm": [spot[0], 0, height], "orientation": angle["pose"]["orientation"]}
                for height in _heights_down(HOLD_HEIGHT_MM)
            ]
            if fits(angle)
            else []
            for spot, angle in zip(spots, angles, strict=True)
        ]
        answers = iter(await self._reach([pose for column in columns for pose in column]))
        for spot, column in zip(spots, columns, strict=True):
            reachable = [fits(next(answers)) for _ in column]
            if column and all(reachable):
                self.orientation = column[0]["orientation"]
                return spot
        # The solver's own jaw angle depends on how the arm is folded when it is asked. After
        # the fall on 20 Dec the arm was folded with its jaws pointing up, the solver kept them
        # up, and no board could be lowered from there (3:23 PM). So try jaw angles of our own:
        # level first, then pointing further down, at the nearest spot that works.
        yaws = [a["pose"]["orientation"]["jaw_yaw_degrees"] for a in angles if a.get("pose")]
        if yaws:
            tries = [
                (
                    spot,
                    {"approach": [math.cos(tip), 0.0, -math.sin(tip)], "jaw_yaw_degrees": yaws[-1]},
                )
                for tip in map(math.radians, (6, 0, 12, 20, 30, 45, 60, 75))
                for spot in spots
            ]
            heights = [HOLD_HEIGHT_MM, *_heights_down(HOLD_HEIGHT_MM)]
            answers = iter(
                await self._reach(
                    [
                        {"position_mm": [spot[0], 0, height], "orientation": angle}
                        for spot, angle in tries
                        for height in heights
                    ]
                )
            )
            for spot, angle in tries:
                if all([fits(next(answers)) for _ in heights]):
                    self.orientation = angle
                    return spot
        raise Problem(
            f"the arm found no spot {HOLD_REACH_MM[0]} to {HOLD_REACH_MM[-1]} mm out where it "
            "can hold a board and also lower it to the bench"
        )

    async def grip(self) -> bool:
        """Close the jaws. True if they stopped on something, False if they closed fully.

        True doesn't prove the board sits well. The engineer checks that by letting go.
        """
        report = await self._job("close the jaws on the board", [{"gripper_opening": 0.0}])
        gripper = (_last_record(report).get("completion") or {}).get("gripper") or {}
        self.gripping = gripper.get("kind") == "stopped_short"
        if self.gripping and self.position:  # picked up low: let go just as low
            self.let_go_height = min(PUT_DOWN_HEIGHT_MM, self.position[2])
        return self.gripping

    async def go(self, target: list[float], lifts=(0, 10, 20, 30, 40)) -> list[float]:
        """Move the jaws to a point, at a jaw angle the arm can hold there. Gives where it went.

        The arm is asked first. If it can't go that low at that spot, it goes as low as it
        can, up to 40 mm higher. Nothing here knows what else is on the bench.
        """
        # A point outside the fence becomes the nearest point inside it. A tilt can carry the
        # jaws past the fence, and the next move then asked for a point "outside" and was
        # refused (simulator rehearsal, 20 Dec 2:59 PM).
        target = inside(target)
        tries = [[target[0], target[1], target[2] + lift] for lift in lifts]
        answers = await self._reach([{"position_mm": point} for point in tries])
        for point, answer in zip(tries, answers, strict=True):
            angle = (answer.get("pose") or {}).get("orientation")
            if fits(answer) and angle:
                self.orientation = {
                    "approach": angle["approach"],
                    "jaw_yaw_degrees": angle["jaw_yaw_degrees"],
                }
                purpose = f"go to x {point[0]:.0f}, y {point[1]:.0f}, z {point[2]:.0f}"
                await self._move(purpose, point, checked=True)
                return point
        raise Problem(
            f"the arm can't reach x {target[0]:.0f}, y {target[1]:.0f}, z {target[2]:.0f} mm"
        )

    async def turn(self, joint: str, degrees: float) -> None:
        """Turn one joint. "roll" turns the jaws about the line they point along, "tilt" tips
        them up or down, and "swing" turns the whole arm about its base.

        RUA checks the joint's limits, the arm's own body and the bench. Nothing here knows
        what else is on the bench.
        """
        index, most, sign = JOINTS[joint]
        if abs(degrees) > most:
            raise Problem(f"one {joint} is {most} degrees at most")
        joints = await self._joints()
        # The arm sags a little under its own weight. In a run of turns (a nod, a wave), start
        # from the joints last sent, not the sagged ones, so the sag doesn't add up.
        if self.turned and all(abs(a - b) < 4 for a, b in zip(self.turned, joints, strict=True)):
            joints = list(self.turned)
        joints[index] += sign * degrees
        self.position = None  # read back afterwards, with the jaw angle the turn gave
        purpose = f"{joint} {degrees:+.0f} degrees"
        for _ in range(len(joints)):
            try:
                await self._job(purpose, [{"goal": {"joints_degrees": joints}}])
                self.turned = list(joints)
                return
            except Problem as problem:
                # A joint past its limit: the turned one, or one that rests on its limit and
                # reads a hair over (simulator, 20 Dec). Go as far as the limit allows.
                limit = re.search(
                    r"Joint (\d+) target is outside \[(-?[\d.]+), (-?[\d.]+)\]", str(problem)
                )
                if not limit or self.stopped:
                    raise
                which = int(limit.group(1))
                low, high = (math.degrees(float(limit.group(n))) for n in (2, 3))
                joints[which] = min(max(joints[which], low + 0.5), high - 0.5)
        raise Problem(f"the arm can't {joint} that far")

    async def flip(self) -> float:
        """Turn what the jaws hold upside down. Gives the degrees it turned: undo with minus that."""
        degrees = 180.0 if (await self._joints())[4] < 0 else -180.0
        await self.turn("roll", degrees)
        return degrees

    async def _joints(self) -> list[float]:
        text = (await self.robot.observe()).text
        arm = json.loads(text[text.index("{") : text.rindex("}") + 1])["arms"][0]
        return list(arm["measured_joints_degrees"])

    async def step(self, direction: str, times: int = 1) -> float:
        """Move the jaws closer (to the engineer), further, lower or higher, in one move.

        `times` steps of 10 mm, cut short at the limits. Gives how far it went, in mm.
        """
        forward, up = STEPS[direction]
        x, y, z = await self._where()
        (low, high), value, what = (
            (FORWARD_LIMITS_MM, x, "in front of its base")
            if forward
            else (HEIGHT_LIMITS_MM, z, "above the bench")
        )
        sign = forward + up
        wanted = value + sign * STEP_MM * max(1, times)
        # A step back towards the limits is always allowed, wherever a stop left the arm.
        reach = min(wanted, max(high, value)) if sign > 0 else max(wanted, min(low, value))
        if abs(reach - value) < 1:
            raise Problem(
                f"the arm won't go any {direction}. Its limits are {low} to {high} mm {what}"
            )
        # As far as the arm can of what was asked: the whole way, then less, then one step.
        tries = [value + (reach - value) * part for part in (1, 0.8, 0.6, 0.4, 0.2)]
        for far in dict.fromkeys([*tries, value + sign * STEP_MM]):
            target = inside([far, y, z] if forward else [x, y, far])
            far = target[0] if forward else target[2]  # less, if the arm would stretch too far
            if abs(far - value) < 1:
                continue
            goal = {"position_mm": target, "orientation": self.orientation}
            [answer] = await self._reach([goal])
            try:
                if fits(answer):
                    await self._move(f"move {direction}", target, checked=True)
                else:
                    # Off the centre line the arm can't keep one jaw angle: it has five
                    # joints, so the jaws turn with it (20 Dec, 2:24 PM). Take the angle it
                    # can hold there.
                    await self.go(target, lifts=(0,))
                return abs(far - value)
            except Problem:
                if self.stopped or abs(far - value) <= STEP_MM:
                    raise
        raise Problem(f"the arm can't move {direction} from here")

    async def put_down(self) -> None:
        """Lower the board to the bench, let go, and come back up with open jaws."""
        if self.orientation is None:
            raise Problem("call present() first, so the arm has a jaw angle to keep")
        x, y, z = await self._where()
        # Straight down from here if the arm can. If not, across to the hold spot first:
        # the arm checked that it can go straight down from there.
        for reach in dict.fromkeys([x, (self.spot or [x])[0]]):
            goals = [
                {"position_mm": [reach, y, height], "orientation": self.orientation}
                for height in ([z] if reach != x else []) + _heights_down(z, self.let_go_height)
            ]
            if all(fits(answer) for answer in await self._reach(goals)):
                break
        else:
            # Not at this jaw angle, which a tilt or a roll may have left. Go down at an angle
            # the arm can hold. If it can't do that either, go() says so and the jaws hold on.
            await self.go([x, y, self.let_go_height])
            await self.open_jaws()
            await self.present()
            return
        x = reach
        self.position = None  # not known again until the move finishes
        await self._job("lower the board to the bench", [{"goal": goal} for goal in goals])
        self.position = [x, y, min(z, self.let_go_height)]
        await self.open_jaws()
        await self.present()

    async def bump(self, fist: bool = True, reach: float = 60.0) -> None:
        """A fist bump in one job: the arm reaches towards the engineer while the jaws close
        most of the way, then comes back while they open. With fist=False the jaws stay open:
        a high five. A held thing stays held.

        The jaws are the slow part. RUA moves them at about 23 degrees a second whatever speed
        the step asks for, so shutting them fully and opening them again takes 7.5 s by itself:
        the whole bump took 11 s on the real arm (20 Dec 3:33 PM). So they close to FIST only.
        """
        x, y, z = await self._where()
        points = (inside([x + STEPS["closer"][0] * reach, y, z]), [x, y, z])
        kept = self.orientation is not None
        goals = [{"position_mm": point, "orientation": self.orientation} for point in points]
        if self.bumped and self.bumped[0] == [x, y, z, self.orientation]:
            goals = self.bumped[1]  # same place as the last bump: the arm said yes already
        elif not kept or not all(fits(answer) for answer in await self._reach(goals)):
            # Not at the jaw angle the arm keeps. Take the angles it can hold at the two points.
            kept, goals = False, []
            for point, answer in zip(
                points, await self._reach([{"position_mm": point} for point in points]), strict=True
            ):
                angle = (answer.get("pose") or {}).get("orientation")
                if not fits(answer) or not angle:
                    raise Problem("the arm can't reach out from here")
                angle = {key: angle[key] for key in ("approach", "jaw_yaw_degrees")}
                goals.append({"position_mm": point, "orientation": angle})
        if kept:
            self.bumped = ([x, y, z, self.orientation], goals)
        out, back = ({"goal": goal, "max_joint_speed_degrees_per_second": 60} for goal in goals)
        if fist and not self.gripping:
            out["gripper_opening"], back["gripper_opening"] = FIST, 1.0
        self.position = None  # not known again until the move finishes
        await self._job("fist bump" if fist else "high five", [out, back])
        self.position = [x, y, z] if kept else None

    async def fist(self) -> None:
        """Close the empty jaws, for a gesture such as a fist bump. Nothing is held afterwards."""
        await self._job("close the jaws into a fist", [{"gripper_opening": 0.0}])
        self.gripping = False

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
        if self.position is None:  # after a stop, a failed move or a GPT run: ask the arm
            text = (await self.robot.observe()).text
            tool = json.loads(text[text.index("{") : text.rindex("}") + 1])["arms"][0]["tool"]
            self.position = [round(value, 1) for value in tool["position_mm"]]
            # Keep the jaw angle the arm really has. It sags a little under load, and from
            # the sagged spot it can't reach the angle it was sent to (20 Dec, 2:12 PM).
            angle = tool["orientation"]
            self.orientation = {
                "approach": angle["approach"],
                "jaw_yaw_degrees": angle["jaw_yaw_degrees"],
            }
        return self.position

    async def _move(self, purpose: str, target: list[float], checked=False, **more) -> None:
        if self.orientation is None:
            raise Problem("call present() first, so the arm has a jaw angle to keep")
        goal = {"position_mm": target, "orientation": self.orientation}
        # Ask before moving, so the arm is never sent a pose it can't reach exactly.
        answer = {"within_tolerance": True} if checked else (await self._reach([goal]))[0]
        if not fits(answer):
            raise Problem(
                f"the arm can't {purpose}: it can't reach there with the jaws at this angle"
            )
        self.position = None  # not known again until the move finishes
        await self._job(purpose, [{"goal": goal, **more}])
        self.position = target

    async def _reach(self, poses: list[dict]) -> list[dict]:
        """What the arm says about each pose, without moving: within_tolerance and pose."""
        if not poses:
            return []
        preview = await self._call(
            "preview_pose", {"poses": [{"pose": pose} for pose in poses]}, "check a pose"
        )
        try:
            return [
                ((result.get("answer") or {}).get("projection") or {}).get("outcome") or {}
                for result in preview["results"]
            ]
        except (KeyError, TypeError, AttributeError):
            raise Problem(f"could not check a pose: {json.dumps(preview)[:200]}")

    async def _job(self, purpose: str, steps: list[dict]) -> dict:
        speed = SPEED if self.gripping else FREE_SPEED
        steps = [{"max_joint_speed_degrees_per_second": speed, **step} for step in steps]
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


def fits(answer: dict) -> bool:
    """True when the arm can take the pose, to within 2 mm and 1 degree.

    RUA's own "within_tolerance" is stricter. From a pose far from the target its search often
    stalls 0.5 to 0.9 mm short and answers no (real arm, 20 Dec 3:25 PM, folded after the
    fall). A move still runs to that closest pose, and under a millimetre is nothing here.
    """
    if answer.get("within_tolerance"):
        return True
    pose = answer.get("pose") or {}
    off, turned = pose.get("position_error_mm"), pose.get("orientation_error_degrees") or 0.0
    return off is not None and off <= 2.0 and turned <= 1.0


def inside(target: list[float]) -> list[float]:
    """The nearest point to `target` that the arm may go to: in the fence, and not stretched out."""
    x, y, z = (
        min(max(value, low), high)
        for value, (low, high) in zip(target, REACH_LIMITS_MM, strict=True)
    )
    out = math.hypot(x, y)
    stretch = math.hypot(out - SHOULDER_MM[0], z - SHOULDER_MM[1])
    if stretch > MOST_STRETCH_MM and out > 0:
        scale = MOST_STRETCH_MM / stretch
        nearer = SHOULDER_MM[0] + (out - SHOULDER_MM[0]) * scale
        x, y, z = x * nearer / out, y * nearer / out, SHOULDER_MM[1] + (z - SHOULDER_MM[1]) * scale
    return [x, y, z]


def _heights_down(height: float, floor: float = PUT_DOWN_HEIGHT_MM) -> list[float]:
    """The heights the board passes on its way down to where the jaws let go."""
    heights = []
    while height - PUT_DOWN_STAGE_MM > floor:
        height -= PUT_DOWN_STAGE_MM
        heights.append(height)
    return [*heights, min(height, floor)]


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
