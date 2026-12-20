"""Check that this computer is ready for the hackathon.

    uv run scripts/check_env.py

It checks the pinned RUA SDK, the OpenAI key and the connection to an arm.
The arm can be a hackathon arm on RUA Cloud or the simulator from
scripts/sim.sh. The script only reads. It never enables or moves the arm.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from importlib.metadata import version

LOCAL_API = "http://127.0.0.1:8792"
# The model RUA's own OpenAI example uses by default.
RUA_DEFAULT_MODEL = "gpt-6.3-astra"

failures = 0


def ok(message: str) -> None:
    print(f"  ok    {message}")


def note(message: str) -> None:
    print(f"  note  {message}")


def bad(message: str, fix: str) -> None:
    global failures
    failures += 1
    print(f"  FAIL  {message}")
    print(f"        Fix: {fix}")


def check_sdk() -> str:
    print("RUA SDK")
    sdk = version("hebbian-rua")
    from hebbian_rua import RuaClient  # noqa: F401
    from hebbian_rua.client.llm.openai import OpenAIRobotTools  # noqa: F401

    python = ".".join(map(str, sys.version_info[:3]))
    ok(f"hebbian-rua {sdk} and its OpenAI adapter import (Python {python})")
    ok(f"openai {version('openai')}")
    return sdk


def check_openai() -> None:
    print("OpenAI key")
    if not os.environ.get("OPENAI_API_KEY"):
        bad(
            "OPENAI_API_KEY is not set",
            "copy .env.example to .env and put the team's key in it",
        )
        return
    import openai

    try:
        models = sorted(model.id for model in openai.OpenAI().models.list())
    except openai.AuthenticationError:
        bad("OpenAI rejected the key", "check the key in .env for typos or expiry")
        return
    except openai.APIConnectionError as error:
        bad(f"could not reach OpenAI ({error})", "check the network, then run this again")
        return
    except openai.APIStatusError as error:
        bad(f"OpenAI answered HTTP {error.status_code}", "check the key's project and credits")
        return
    ok(f"the key works and can use {len(models)} models")
    if RUA_DEFAULT_MODEL in models:
        ok(f"{RUA_DEFAULT_MODEL} is available (the default in RUA's example)")
    else:
        note(f"{RUA_DEFAULT_MODEL} is not available to this key, so pick another model")
    voice = [m for m in models if any(word in m for word in ("realtime", "transcribe", "tts"))]
    if voice:
        note("voice models on this key: " + ", ".join(voice[:10]))


def is_laptop_camera(name: str) -> bool:
    return name == "laptop" or name.startswith("laptop:")


def check_laptop_camera() -> None:
    """CAMERA_OVERHEAD=laptop[:NAME] is a USB camera on this laptop that GPT reads directly."""
    wanted = os.environ.get("CAMERA_OVERHEAD") or ""
    if not is_laptop_camera(wanted):
        return
    print("Laptop camera")
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from projectx.camera import CameraError, LaptopCamera

    try:
        with LaptopCamera(wanted.partition(":")[2].strip()) as camera:
            size = len(camera.snapshot()) // 1024
            if size < 12:  # an all-black frame is about 7 KB. A real scene is 25 KB or more
                bad(
                    f"CAMERA_OVERHEAD={wanted}: {camera.name} gives a blank picture "
                    f"({size} KB a frame)",
                    "uncover the lens. A phone lying on its back camera gives black frames",
                )
            else:
                ok(f"CAMERA_OVERHEAD={wanted}: {camera.name} gives pictures ({size} KB a frame)")
    except CameraError as error:
        bad(
            f"CAMERA_OVERHEAD={wanted}: {error}",
            "plug the camera into this laptop. See the cameras with: "
            "uv run python -m projectx.camera",
        )


def same_origin(first: str, second: str) -> bool:
    return first.rstrip("/") == second.rstrip("/")


def check_arm(sdk: str) -> bool:
    """Ask the rua CLI what it can reach. Returns whether to try the SDK too."""
    print("Arm (through the rua CLI)")
    rua = shutil.which("rua")
    if rua is None:
        bad("the rua CLI is not on PATH", "run this script with `uv run`")
        return False
    result = subprocess.run([rua, "doctor"], capture_output=True, text=True)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        bad("`rua doctor` gave no report", (result.stderr or result.stdout).strip()[:300])
        return False

    api_url = report.get("api_url", "?")
    local = same_origin(api_url, LOCAL_API)
    server = report.get("server", {})
    if server.get("status") != "ok":
        if server.get("http_status") in (401, 403):
            bad(
                f"the RUA server at {api_url} refused us (HTTP {server['http_status']})",
                "sign in with `uv run rua auth login`. If RUA_API_TOKEN is set, it may be "
                "wrong or expired",
            )
        elif local:
            bad(
                f"no RUA server is running at {api_url}",
                "start the simulator with ./scripts/sim.sh, or connect to a real arm (README.md)",
            )
        else:
            reason = server.get("detail") or f"HTTP {server.get('http_status', '?')}"
            bad(
                f"could not reach the RUA server at {api_url} ({reason})",
                "check the network and RUA_API_URL, then run this again",
            )
        return False

    server_version = (server.get("version") or {}).get("version", "unknown")
    if server_version == sdk:
        ok(f"server at {api_url} runs RUA {server_version}, the same as our SDK")
    else:
        bad(
            f"server at {api_url} runs RUA {server_version} but our SDK is {sdk}",
            f'set "hebbian-rua[openai]=={server_version}" in pyproject.toml, '
            "run `uv sync`, and tell the team",
        )

    robots = report.get("robots", {})
    available = robots.get("available") or []
    if robots.get("status") != "ok" or not available:
        detail = str(robots.get("detail", "none assigned"))
        if "only local loopback callers" in detail:
            bad(
                f"the RUA server at {api_url} only takes calls from its own computer",
                "reach the arm through RUA Cloud, or open a tunnel to the Raspberry Pi with "
                "./scripts/pi_tunnel.sh USER@PI_ADDRESS (see README.md)",
            )
        else:
            bad(
                f"no robot is available ({detail})",
                "run `uv run rua arms robots`, then `uv run rua select ROBOT_ID`",
            )
        return False
    selected = (robots.get("selected") or {}).get("id")
    if selected is None and len(available) > 1:
        bad(
            f"{len(available)} robots are available and none is selected",
            "run `uv run rua select ROBOT_ID` with our arm's ID",
        )
    for robot in available:
        if selected is not None and robot.get("id") != selected:
            continue
        name = robot.get("alias") or robot.get("id")
        if robot.get("can_control"):
            ok(f"robot {name}: we can control it (readiness: {robot.get('readiness')})")
        else:
            bad(
                f"robot {name}: we can read it but not control it",
                "ask the organisers for control access",
            )
        for arm in robot.get("arms") or []:
            if arm.get("feedback_fresh"):
                ok(f"arm {arm.get('name')}: live feedback, mode {arm.get('mode')}")
            else:
                bad(
                    f"arm {arm.get('name')}: no fresh feedback",
                    "check the arm's power and USB cable, or wait for its controller to connect",
                )
        cameras = [c["name"] for c in robot.get("cameras") or [] if c.get("available")]
        note("cameras streaming now: " + (", ".join(cameras) or "none"))
        for role in ("CAMERA_OVERHEAD", "CAMERA_WRIST"):
            wanted = os.environ.get(role)
            if not wanted:
                bad(
                    f"{role} is not set, so our code can't tell which camera to use",
                    f"put {role}=NAME in .env, with a name from the line above. "
                    "To add a phone as a camera: uv run scripts/phone_camera.py",
                )
            elif is_laptop_camera(wanted):
                note(f"{role}={wanted} is plugged into this laptop, not RUA (see Laptop camera)")
            elif wanted in cameras:
                ok(f"{role}={wanted} is streaming")
            else:
                bad(
                    f"{role}={wanted} is not streaming",
                    f"start that camera. If it's a phone: uv run scripts/phone_camera.py {wanted}",
                )

    sdk_url = os.environ.get("RUA_API_URL") or LOCAL_API
    if not same_origin(sdk_url, api_url):
        bad(
            f"the CLI uses {api_url} but our Python code would use {sdk_url}",
            f"set RUA_API_URL={api_url.rstrip('/')} in .env (see README.md)",
        )
        return False
    return True


async def read_state() -> tuple[str, list[str]]:
    from hebbian_rua import RuaClient

    async with RuaClient(bearer_token=os.environ.get("RUA_API_TOKEN") or None) as client:
        state = await client.state()
        arms = [
            f"{arm.arm}: mode {arm.mode}, "
            + ("joints measured" if arm.measured_joints else "no joint feedback yet")
            for arm in state.arms
        ]
        return getattr(state, "robot", None) or "unnamed", arms


def check_sdk_connection() -> None:
    print("Arm (through the Python SDK, as our agent will connect)")
    try:
        robot, arms = asyncio.run(asyncio.wait_for(read_state(), timeout=20))
    except Exception as error:  # noqa: BLE001 - report whatever the SDK raised
        bad(
            f"the SDK could not read the arm ({type(error).__name__}: {error})"[:400],
            "for a cloud arm, set RUA_API_URL, RUA_ROBOT and RUA_API_TOKEN in .env. For a "
            "tunnel to the Raspberry Pi, leave them out (see README.md)",
        )
        return
    for arm in arms:
        ok(arm)
    # Only our simulator reports a robot named "...mujoco". A tunnel to the Pi puts the
    # real arm at 127.0.0.1 too, so the address alone doesn't tell them apart.
    sdk_url = os.environ.get("RUA_API_URL") or LOCAL_API
    if same_origin(sdk_url, LOCAL_API) and "mujoco" in robot.lower():
        note(f"this is the simulator ({robot}). Nothing real will move")
    else:
        note(
            f"this is a REAL arm ({robot}). Our app moves it only with --real-arm, "
            "and only with a person watching"
        )


def main() -> int:
    sdk = check_sdk()
    from hebbian_rua.client.environment import load_environment

    env_file = load_environment()
    note(f"settings loaded from {env_file}" if env_file else "no .env file found here")
    check_openai()
    check_laptop_camera()
    if check_arm(sdk):
        check_sdk_connection()
    print()
    if failures:
        print(f"Not ready: {failures} check(s) failed.")
        return 1
    print("Ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
