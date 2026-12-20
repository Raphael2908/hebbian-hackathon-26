"""The agent lane: GPT plans the steps and drives the arm through RUA's tools.

Other lanes may call:

    result = await run("put the flux on the tray")        one request, then the arm goes home

    async with connect() as bench:                         several requests in one sitting
        result = await bench.do("show me the board up close")

Both return a Result(outcome, reason). They raise Problem when the run can't start,
such as a missing key or a camera that isn't streaming.

    async with arm_session() as (client, arm_name):        the arm alone: no GPT, no cameras

CAMERA_OVERHEAD=laptop (or laptop:NAME) takes the overhead view from a USB camera on
this laptop through projectx.camera, since RUA only sees cameras on the arm's own
computer. GPT gets a fresh frame from it wherever it gets RUA's images.
"""

import asyncio
import base64
import json
import os
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit

from hebbian_rua import (
    RobotToolCall,
    RobotToolResult,
    RobotTools,
    RobotToolSpec,
    RuaClient,
    TaskOutcome,
    agent_task,
    filter_job_actions,
)
from hebbian_rua.client.contract.server_api import ArmMode
from hebbian_rua.client.environment import load_environment
from hebbian_rua.client.llm.openai import OpenAIRobotTools
from hebbian_rua.client.llm.robot_tools import RequiredCameraUnavailable

from projectx.camera import CameraError, LaptopCamera

LOCAL_API = "http://127.0.0.1:8792"
LAPTOP = "laptop"  # CAMERA_OVERHEAD=laptop or laptop:NAME means a USB camera on this laptop
DEFAULT_MODEL = "gpt-6.3-astra"  # override with OPENAI_MODEL in .env
MAX_TURNS = 40
SPEED_CAP = 40  # degrees a second. GPT's moves stay slow enough to watch, and to stop
SPEED = "max_joint_speed_degrees_per_second"

# Fixed spots on our bench, in mm in the arm's world frame. Fill this in once the
# board, the tool holders and the tray are taped down on the day.
BENCH_LAYOUT = "No fixed spots are measured yet. Find things with the cameras."

INSTRUCTIONS = """\
You control an SO-101 robot arm on an electronics workbench. You work for the \
engineer at that bench, who asks for things in plain words. Carry out the request \
with the robot tools, then call finish alone with the outcome and one or two plain \
sentences for the engineer.

Cameras: "{overhead}" shows the whole bench from above. It is flat, so it cannot \
judge height. "{wrist}" is the close-up view. Frames are not synced with the arm, \
so an image may be slightly behind the arm's pose.{camera_note}

Motion: use Cartesian targets and gripper actions. Pose targets are in the server \
world frame, in mm: +X is forward from the base, +Y is left when facing +X, and +Z \
is up. Keep targets 150 to 400 mm from the base. The tool position is a fixed \
point in the tool frame, not the fingertips. The arm only avoids itself and the \
table. It does not know about objects on the bench, so approach things from above \
and move slowly near them. preview_pose answers whether a pose is reachable \
without moving.

Outcomes: a job can end as completed, limited, stopped_short, tripped, timed_out \
or faulted. Read every outcome. For a limited move, pose_limited.advice, when \
present, describes the shortfall and a reachable alternative. A gripper that \
stops short does not prove it holds anything, so confirm a grasp with a camera. \
After each step, look again and check it worked. Retry at most twice, then finish \
with outcome failed and say what went wrong. If the request is unsafe or outside \
what this arm can do, do not move: finish with outcome failed and say why.

Picking something up: when asked to grab, fetch, pick up or bring a thing, find it in \
the "{overhead}" image first. If you cannot see it, do not move: finish with outcome \
failed and say you cannot see it. The gripper shows in that image too, you know its \
position in mm, and the arm's base is at x 0, y 0: use the two as a ruler to estimate \
where the thing is. Open the jaws fully before you go near it. Come at it from above, \
with the jaws pointing down or steeply down. This arm has five joints, so it cannot hold \
every jaw angle at every spot, and with the jaws straight down it reaches only about \
70 mm high and 270 mm out. Ask preview_pose before each move. When a pose is not \
reachable, use the alternative it reports, or preview the position with no orientation \
to learn an angle the arm can hold there. Stop about 50 mm above the thing and look. \
"{wrist}" looks the way the jaws point, and the jaws show at the bottom of its picture. \
Correct sideways in steps of 10 to 30 mm until the thing is between the jaws, with the \
jaws closing across its narrow side. Then go down until the jaws are around it, close \
them, lift it 60 mm and look again to check it came up with the jaws. If it did not, \
open the jaws and try again, twice at most. Other things on the bench are in the way: \
never pass through them, and keep clear of hands. Finish with the thing held in the air, \
and tell the engineer to say "let go" to have it set down.

Bench layout: {layout}

Robot context: {context}"""

FINISH = RobotToolSpec(
    name="finish",
    description="End the run and report how the request went. Call it alone.",
    parameters_schema={
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": ["succeeded", "failed", "unknown"]},
            "reason": {
                "type": "string",
                "description": "One or two plain sentences for the engineer at the bench.",
            },
        },
        "required": ["outcome", "reason"],
        "additionalProperties": False,
    },
)

LAPTOP_NOTE = (
    " The \"{overhead}\" camera is not one of the robot tools' cameras, so don't ask "
    "observe_robot for it. You get a fresh image from it automatically at the start, "
    "after every move and whenever you call observe_robot."
)


class Problem(Exception):
    """The run can't start or can't go on. The message says what to fix."""


@dataclass(frozen=True)
class Result:
    outcome: str  # succeeded, failed, unknown or stopped
    reason: str


class BenchTools(RobotTools):
    """RUA's robot tools plus finish."""

    finished: Result | None = None

    @property
    def tools(self) -> list[RobotToolSpec]:
        return [*super().tools, FINISH]

    async def execute(
        self,
        calls: Sequence[RobotToolCall],
        wrap=None,
        *,
        expected_revision: int | None = None,
        expected_revisions: Mapping[str, int] | None = None,
    ) -> list[RobotToolResult]:
        for call in calls:  # GPT never moves the arm faster than SPEED_CAP
            steps = call.arguments.get("steps") if isinstance(call.arguments, dict) else None
            for step in steps if call.name == "run_job" and isinstance(steps, list) else []:
                if isinstance(step, dict) and ("goal" in step or "gripper_opening" in step):
                    step[SPEED] = min(step.get(SPEED) or SPEED_CAP, SPEED_CAP)
        if not any(call.name == "finish" for call in calls):
            return await super().execute(
                calls,
                wrap,
                expected_revision=expected_revision,
                expected_revisions=expected_revisions,
            )
        arguments = calls[0].arguments if isinstance(calls[0].arguments, dict) else {}
        outcome, reason = arguments.get("outcome"), arguments.get("reason")
        if len(calls) != 1 or outcome not in ("succeeded", "failed", "unknown") or not reason:
            text = "Call finish alone, with an outcome and a reason. Nothing in this batch ran."
            return [RobotToolResult(call, text, is_error=True, data=text) for call in calls]
        self.finished = Result(outcome, str(reason))
        return [RobotToolResult(calls[0], str(reason), is_error=False, data={"finished": True})]


def _must_stop(results: Sequence[RobotToolResult]) -> bool:
    return any(
        result.halt
        or (result.interrupted and not result.needs_fresh_observation)
        or result.motion_outcome_uncertain
        for result in results
    )


def _needs_live_observation(call: RobotToolCall) -> bool:
    if call.name == "preview_pose":
        return False
    return not (
        call.name == "observe_robot"
        and isinstance(call.arguments, dict)
        and call.arguments.get("source") == "last_job_run"
    )


def _next_revisions(
    previous: Mapping[str, int], results: Sequence[RobotToolResult]
) -> Mapping[str, int] | None:
    """The arm revisions the next turn can rely on, or None to look again first."""
    if any(result.needs_fresh_observation for result in results):
        return None
    live = [result for result in results if _needs_live_observation(result.call)]
    if not live:
        return previous
    if len(live) == 1 and live[0].call.name == "observe_robot":
        return live[0].observed_revisions
    return None


def _one_line(text: str, limit: int = 220) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _describe(call: RobotToolCall) -> str:
    arguments = call.arguments if isinstance(call.arguments, dict) else {}
    purpose = arguments.get("purpose")
    if purpose:
        return f"{call.name}: {_one_line(purpose)}"
    return f"{call.name} {_one_line(json.dumps(arguments))}"


def _summarize(text: str) -> str:
    """A job result as one short line for the screen. The model gets the full text."""
    try:
        data = json.loads(text)
    except ValueError:
        return _one_line(text)
    if not isinstance(data, dict) or "phase" not in data:
        return _one_line(text)
    parts = [str(data["phase"].get("state", "?"))]
    for step in data.get("steps") or []:
        for entry in step:
            record = entry.get("record") or {}
            line = f"{record.get('label', 'step')} {(record.get('completion') or {}).get('outcome', '?')}"
            if record.get("goal_status"):
                line += f" ({record['goal_status']})"
            advice = (record.get("pose_limited") or {}).get("advice")
            if advice:
                line += ": " + advice.split(". ")[0]
            parts.append(line)
    return _one_line("; ".join(parts), 320)


def _laptop_match(name: str) -> str | None:
    """For a camera named laptop or laptop:NAME, the NAME part (maybe empty). Else None."""
    if name == LAPTOP or name.startswith(LAPTOP + ":"):
        return name[len(LAPTOP) + 1 :].strip()
    return None


async def _laptop_view(camera: LaptopCamera, label: str) -> dict:
    """A fresh frame from the laptop's camera, in the same form as RUA's camera images."""
    try:
        jpeg = await asyncio.to_thread(camera.snapshot)
    except CameraError as error:
        raise Problem(f"the laptop camera stopped ({error}). Nothing more was moved.")
    return {
        "role": "user",
        "content": [
            {"type": "input_text", "text": f"Camera: {label} (on the laptop, taken just now)"},
            {
                "type": "input_image",
                "image_url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(),
                "detail": "auto",
            },
        ],
    }


async def _drive(
    robot: BenchTools,
    request: str,
    model: str,
    instructions: str,
    say: Callable[[str], None],
    laptop: tuple[LaptopCamera, str] | None = None,
) -> Result:
    from openai import APIConnectionError, APIStatusError, AsyncOpenAI, AuthenticationError

    adapter = OpenAIRobotTools(robot)
    pending: list = [{"role": "user", "content": request}]
    previous_response_id: str | None = None
    revisions: Mapping[str, int] | None = None
    looked = False  # GPT asked to look last turn, so it gets the laptop's view too
    async with AsyncOpenAI() as openai:
        for _ in range(MAX_TURNS):
            if revisions is None:
                observation = await adapter.observe(wait_for_recovery=True)
                pending.append(observation.message)
                revisions = observation.revisions
                looked = True
            if looked and laptop is not None:
                pending.append(await _laptop_view(*laptop))
            looked = False
            try:
                response = await openai.responses.create(
                    model=model,
                    instructions=instructions,
                    tools=adapter.tools,
                    input=pending,
                    previous_response_id=previous_response_id,
                    store=True,
                )
            except AuthenticationError:
                raise Problem("OpenAI rejected OPENAI_API_KEY. Check the key in .env.")
            except APIConnectionError as error:
                raise Problem(f"could not reach OpenAI ({error}). Check the Wi-Fi.")
            except APIStatusError as error:
                raise Problem(
                    f"OpenAI refused the request for model {model} "
                    f"(HTTP {error.status_code}: {_one_line(error.message)})"
                )
            if response.status != "completed":
                detail = response.incomplete_details or response.error
                raise Problem(f"OpenAI did not finish its reply ({response.status}: {detail})")
            if response.output_text.strip():
                say(f"gpt: {_one_line(response.output_text, 400)}")
            for call in adapter.tool_calls(response):
                if call.name != "finish":
                    say(f"step: {_describe(call)}")
            turn = await adapter.execute(
                response, expected_revisions=revisions, include_model_output=False
            )
            for result in turn.results:
                if result.call.name != "finish":
                    mark = "issue" if result.is_error else "ok"
                    say(f"  {mark}: {_summarize(result.text)}")
            previous_response_id = response.id
            pending = list(turn.messages)
            looked = any(result.call.name == "observe_robot" for result in turn.results)
            if robot.finished is not None:
                return robot.finished
            if _must_stop(turn.results):
                return Result("stopped", "The arm stopped on a fault or an interruption.")
            if not turn.results:
                reason = response.output_text.strip() or "GPT stopped without reporting."
                return Result("unknown", reason)
            revisions = _next_revisions(revisions, turn.results)
    return Result("failed", f"Gave up after {MAX_TURNS} turns.")


class Bench:
    """A connected, enabled arm. Get one from connect()."""

    def __init__(
        self,
        client: RuaClient,
        arm_name: str,
        overhead: str,
        wrist: str,
        model: str,
        laptop: LaptopCamera | None = None,
    ):
        self.client, self.arm_name, self.model = client, arm_name, model
        self.overhead, self.wrist = overhead, wrist
        self.laptop = laptop  # the overhead camera, when it is on this laptop and not in RUA

    async def do(self, request: str, *, say: Callable[[str], None] = print) -> Result:
        """Let GPT carry out one request on the arm."""
        in_rua = [self.wrist] if self.laptop else [self.overhead, self.wrist]
        async with agent_task(
            self.client, request, report_error=lambda message: say(f"warning: {message}")
        ) as task:
            robot = task.robot_tools(
                BenchTools(self.client, self.arm_name, required_cameras=in_rua).map_tools(
                    filter_job_actions(lambda action: action != "joints")
                )
            )
            instructions = INSTRUCTIONS.format(
                overhead=self.overhead,
                wrist=self.wrist,
                camera_note=LAPTOP_NOTE.format(overhead=self.overhead) if self.laptop else "",
                layout=BENCH_LAYOUT,
                context=json.dumps(await robot.context()),
            )
            laptop = (self.laptop, self.overhead) if self.laptop else None
            try:
                result = await _drive(robot, request, self.model, instructions, say, laptop)
            except RequiredCameraUnavailable as error:
                raise Problem(f"a camera stopped streaming ({error}). Nothing more was moved.")
            if result.outcome in ("succeeded", "failed"):
                task.outcome = TaskOutcome(result.outcome)
            task.detail = result.reason
            return result


async def _park(arm, say: Callable[[str], None]) -> None:
    """Send the arm home and power it off. Disconnecting alone leaves it powered."""
    say("sending the arm home and powering it off")
    detail = ""
    for _ in range(10):
        try:
            result = await arm.disable()
            if result.completed:
                return
            detail = str(getattr(result.record, "detail", result))
            # After Ctrl+C a cancelled job can still hold the arm. Stop it, then try again.
            await arm.stop()
        except Exception as error:
            detail = str(error)
        await asyncio.sleep(0.5)
    say(f"warning: THE ARM IS STILL POWERED ({_one_line(detail)}).")
    say("warning: when it is clear, run: uv run rua connect && uv run rua disable")


LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
NEEDS_A_WATCHER = (
    "Someone must be watching the arm, with the power cutoff in reach. "
    "Then run this again with --real-arm."
)


def _explain(error: Exception, host: str | None) -> str:
    """Why the arm's server turned us away, and what to do about it."""
    text = _one_line(str(error), 300)
    if "only local loopback callers" in text:
        return (
            f"the arm's server at {host} only takes calls from its own computer. Reach it "
            "through RUA Cloud, or open a tunnel to the Raspberry Pi with "
            './scripts/pi_tunnel.sh (see "Connect to an arm" in README.md).'
        )
    if "401" in text or "403" in text:
        return (
            f"the arm's server at {host} refused us ({text}). Sign in with "
            "`uv run rua auth login` and check RUA_API_TOKEN in .env."
        )
    if "record" in text.lower():
        return f"the arm's server can't record this session ({text}). Try --no-record."
    return (
        f"could not connect to the arm's server at {host} ({type(error).__name__}: {text}). "
        "Run: uv run scripts/check_env.py"
    )


@asynccontextmanager
async def arm_session(
    *,
    real_arm: bool = False,
    record: bool | None = None,
    say: Callable[[str], None] = print,
    before_enable: Callable[[RuaClient], Awaitable[None]] | None = None,
) -> AsyncGenerator[tuple[RuaClient, str]]:
    """Connect to the arm and enable it, with no GPT and no cameras. Gives (client, arm name).

    On the way out, it sends the arm home and powers it off.

    A real arm needs real_arm=True. The server says which it is: only our simulator
    reports a robot named "...mujoco". A tunnel to the Raspberry Pi puts the real arm
    at 127.0.0.1 too, so the address alone doesn't tell.

    RUA records the session unless record is False. Left as None, it records a real
    arm and not the simulator, which can't record.

    before_enable runs once the server has answered and before the arm gets power. Use
    it for a check that should stop the run early, and raise Problem from it.
    """
    load_environment()
    url = os.environ.get("RUA_API_URL") or LOCAL_API
    host = urlsplit(url).hostname
    if host not in LOCAL_HOSTS and not real_arm:
        raise Problem(f"{host} is a real arm. {NEEDS_A_WATCHER}")
    try:
        async with AsyncExitStack() as stack:
            try:
                client = await stack.enter_async_context(
                    RuaClient(bearer_token=os.environ.get("RUA_API_TOKEN") or None)
                )
                robot_name = getattr(await client.state(), "robot", None) or "unnamed"
                simulated = host in LOCAL_HOSTS and "mujoco" in robot_name.lower()
                if not simulated and not real_arm:
                    raise Problem(
                        f"the server at {host} drives a real arm ({robot_name}), not our "
                        f"simulator. {NEEDS_A_WATCHER}"
                    )
                if before_enable is not None:
                    await before_enable(client)
                arm_name = await client.resolve_arm_name()
                await stack.enter_async_context(
                    client.session(record=not simulated if record is None else record)
                )
                arm = client.arm(arm_name)
                if (await arm.state()).mode != ArmMode.holding:
                    enabled = await arm.enable()
                    if not enabled.completed:
                        raise Problem(f"could not enable the arm: {enabled}")
            except Problem:
                raise
            except Exception as error:
                raise Problem(_explain(error, host)) from error
            kind = "the simulator" if simulated else f"a REAL arm ({robot_name})"
            say(f"connected to {kind}: arm {arm_name} at {host}")
            try:
                yield client, arm_name
            finally:
                await _park(arm, say)
    except ConnectionError as error:
        raise Problem(f"lost the connection to the arm's server at {host} ({error})")


@asynccontextmanager
async def connect(
    *, real_arm: bool = False, record: bool | None = None, say: Callable[[str], None] = print
) -> AsyncGenerator[Bench]:
    """Connect to the arm for GPT and enable it. On the way out, send it home and power it off.

    This is arm_session() plus what GPT needs: the OpenAI key and both cameras.
    """
    load_environment()
    if not os.environ.get("OPENAI_API_KEY"):
        raise Problem("OPENAI_API_KEY is not set. Put the team's key in .env.")
    overhead, wrist = os.environ.get("CAMERA_OVERHEAD"), os.environ.get("CAMERA_WRIST")
    if not overhead or not wrist:
        raise Problem(
            "CAMERA_OVERHEAD and CAMERA_WRIST must both be set in .env. "
            "See the camera names with: uv run rua camera list"
        )
    model = os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    laptop_match = _laptop_match(overhead)
    async with AsyncExitStack() as stack:
        laptop = None
        if laptop_match is not None:
            # Open the laptop's camera first, so a missing camera stops us before the arm.
            laptop = LaptopCamera(laptop_match)
            try:
                await asyncio.to_thread(laptop.start)
            except CameraError as error:
                raise Problem(f"the overhead camera on this laptop can't be used: {error}")
            stack.callback(laptop.close)
            overhead = "overhead"  # the name GPT sees for it
        in_rua = [wrist] if laptop else [overhead, wrist]

        async def cameras_are_streaming(client: RuaClient) -> None:
            streaming = await client.camera_names()
            missing = [name for name in in_rua if name not in streaming]
            if missing == [wrist] and laptop:
                # The app works from the top-down camera on this laptop. The gripper camera
                # went down with the arm's Raspberry Pi on 20 Dec at 3:02 PM: don't let that
                # stop a run. Only "arm, ..." (GPT turn by turn) looks through it.
                say(f"gripper camera {wrist} is not streaming: carrying on without it")
                return
            if missing:
                raise Problem(
                    f"camera {' and '.join(missing)} is not streaming "
                    f"(streaming now: {', '.join(streaming) or 'none'}). "
                    "For a phone, run: uv run scripts/phone_camera.py NAME"
                )

        client, arm_name = await stack.enter_async_context(
            arm_session(
                real_arm=real_arm, record=record, say=say, before_enable=cameras_are_streaming
            )
        )
        say(f"GPT model: {model}")
        if laptop:
            say(f"overhead camera: {laptop.name}, on this laptop")
        yield Bench(client, arm_name, overhead, wrist, model, laptop)


async def run(
    request: str,
    *,
    real_arm: bool = False,
    record: bool | None = None,
    say: Callable[[str], None] = print,
) -> Result:
    """Connect, carry out one request, send the arm home and disconnect."""
    async with connect(real_arm=real_arm, record=record, say=say) as bench:
        return await bench.do(request, say=say)
