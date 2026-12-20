"""Exercise the app's real listener, frame freshness and local screen on saved photos.

Applies team-app.patch to a disposable copy only. Does not run demo(), start(),
the speech model, a device driver or a robot session. Run in a fresh process.
"""

import asyncio
import base64
from http.client import HTTPConnection
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, patch

from .link.board_inspection import HOME, PACKAGE, PYTHON, SolderLink


def no_device(*args, **kwargs):
    raise AssertionError("Unexpected call to a real device or service")


def sdk_boundary():
    """Leave the SDK out of this test, including on Windows where its wheel is unavailable."""

    def module(name, **items):
        m = ModuleType(name)
        m.__dict__.update(items)
        sys.modules[name] = m

    class Tools:
        __init__ = no_device

    module(
        "hebbian_rua",
        RobotTools=Tools,
        RobotToolCall=object,
        RobotToolResult=object,
        RobotToolSpec=SimpleNamespace,
        RuaClient=no_device,
        TaskOutcome=str,
        agent_task=no_device,
        filter_job_actions=no_device,
    )
    module("hebbian_rua.client.contract.server_api", ArmMode=SimpleNamespace(holding="holding"))
    module("hebbian_rua.client.environment", load_environment=no_device)
    module("hebbian_rua.client.llm.openai", OpenAIRobotTools=no_device)
    module("hebbian_rua.client.llm.robot_tools", RequiredCameraUnavailable=RuntimeError)


def load_listener():
    repo = HOME.parents[1]
    file = "projectx/app/__main__.py"
    with TemporaryDirectory() as folder:
        from pathlib import Path

        target = Path(folder) / file
        target.parent.mkdir(parents=True)
        shutil.copyfile(repo / file, target)
        patch_file = HOME / "team-app.patch"
        if "from projectx.inspection import" not in target.read_text("utf-8"):
            subprocess.run(["git", "apply", "--check", str(patch_file)], cwd=folder, check=True)
            subprocess.run(["git", "apply", str(patch_file)], cwd=folder, check=True)
        spec = importlib.util.spec_from_file_location("projectx.app._inspection_preview", target)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


def pictures():
    # Encode three distinct JPEGs for a saved-photo rehearsal. No claim of live accuracy.
    script = """
import base64,cv2,sys
image=cv2.imread(sys.argv[1])
for q in (95,94,93):
    print(base64.b64encode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,q])[1]).decode())
"""
    data = subprocess.check_output(
        [str(PYTHON), "-I", "-c", script, str(PACKAGE / "viewer/photos/03.png")]
    )
    return [base64.b64decode(s) for s in data.splitlines()]


def get(screen, path):
    c = HTTPConnection("127.0.0.1", screen.server.server_port, timeout=2)
    try:
        c.request("GET", path)
        res = c.getresponse()
        assert res.status == 200
        return res.read()
    finally:
        c.close()


async def exercise(mod, screen, frames):
    from projectx.camera import LaptopCamera
    import projectx.inspection as inspection

    holder = SimpleNamespace(stop=AsyncMock(), gripping=True, act=no_device, command=no_device)
    # The constructor just allocates storage. Never enter the camera context or run ffmpeg.
    camera = LaptopCamera()
    camera.start = no_device
    camera._process = SimpleNamespace(poll=lambda: None)
    app = mod.App(screen, SimpleNamespace(laptop=camera), holder, spoken=False)

    def frame(jpeg, age=0):
        with camera._lock:
            camera._frame, camera._frame_time = jpeg, time.monotonic() - age

    mod.intent = no_device
    mod.connect = no_device
    mod.check_now = no_device
    link = SolderLink(rehearsal=True)

    async def lines():
        frame(frames[0], age=20)
        assert await app.picture() is None
        yield "check for me"
        await asyncio.wait_for(link.task, 5)
        assert screen.warnings[0]["kind"] == "unclear" and not screen.pictures
        print("PASS stale view produces UNCLEAR and no photo")
        frame(frames[0])
        yield "Hey Jarvis, check my solder."
        task = link.task
        yield "Check joint"
        assert link.task is task
        for f in frames[1:]:
            await asyncio.sleep(0.38)
            frame(f)
        await asyncio.wait_for(task, 22)
        state = json.loads(get(screen, "/state"))
        row = state["warnings"][0]
        assert row["kind"] == "pass" and "Saved photo test" in row["text"], row
        jpeg = get(screen, f"/picture/{row['picture']}")
        assert jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9")
        print("PASS duplicate requests coalesced, fresh views, browser verdict and JPEG")
        count = screen.count
        frame(frames[0])
        yield "Check my solder"
        await asyncio.sleep(0.1)
        yield "stop, check joint"
        await asyncio.sleep(0.25)
        holder.stop.assert_awaited_once()
        assert link.task.cancelled() and screen.count == count
        print("PASS immediate stop, cancelled review and no late result")

    with patch.object(inspection, "SolderLink", return_value=link):
        await app.listen(lines())
    assert link.process is None
    # Disable the feature and verify the team's original check action is reachable.
    os.environ.pop("SOLDER_LOCAL", None)
    mod.intent = AsyncMock(return_value=("check", 1))
    mod.check_now = AsyncMock(return_value="Mock GPT review")

    async def fallback():
        frame(frames[0])
        yield "Check for me"

    await asyncio.wait_for(app.listen(fallback()), 3)
    mod.check_now.assert_awaited_once_with(None, screen, photos=[frames[0]])
    print("PASS disabled switch reaches the original check handler (mocked)")


def run():
    sdk_boundary()
    os.environ["SOLDER_LOCAL"] = "1"
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    mod = load_listener()
    from projectx.app import screen

    screen.PORT = 0
    frames = pictures()
    window = screen.Screen(open_browser=False)
    try:
        asyncio.run(exercise(mod, window, frames))
    finally:
        window.close()
        window.server.server_close()
