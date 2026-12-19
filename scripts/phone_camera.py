"""Use an iPhone (or any phone, tablet or laptop webcam) as a RUA camera.

    uv run scripts/phone_camera.py              camera named "overhead"
    uv run scripts/phone_camera.py bench_side   any other name
    uv run scripts/phone_camera.py --new        replace a feed that is already live

It asks the RUA server for an invite, shows its QR code on this screen, waits
for the phone to start streaming, then saves one frame so you can check the
view. It needs a server with live video (LiveKit) switched on, such as the
event's cloud arm. Our local simulator can't take phone cameras.

The invite is a secret: anyone holding it can publish as this camera. The QR
page is written to snapshots/ (git ignores it) and deleted when the phone
connects.
"""

import argparse
import html
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "snapshots"
WAIT_SECONDS = 180
QR_PREFIX = "data:image/svg+xml;base64,"

PAGE = """<!doctype html>
<meta charset="utf-8">
<title>Scan with the phone: {name}</title>
<body style="font: 20px/1.5 system-ui; max-width: 34em; margin: 2em auto; text-align: center">
<h1>Camera "{name}"</h1>
<img src="{qr}" alt="Invite QR code" style="width: 22em; max-width: 90%">
<ol style="text-align: left">
<li>Scan this code with the phone's camera and open the link.</li>
<li>Tap <b>Start streaming</b> and allow camera access. Pick the rear camera.</li>
<li>If the picture is sideways, use <b>Rotate camera</b> on the phone.</li>
<li>Keep that page open and the phone unlocked and on power.</li>
</ol>
<p style="color: #a00">This code is a secret. Don't photograph or share this page.</p>
</body>
"""


def rua(*args: str) -> tuple[bool, object]:
    """Run the rua CLI. Returns (worked, parsed JSON or error detail)."""
    binary = os.environ.get("RUA_BIN") or shutil.which("rua")
    if binary is None:
        sys.exit("phone: the rua CLI is not on PATH. Run this with `uv run`.")
    result = subprocess.run([binary, *args], capture_output=True, text=True)
    text = result.stdout if result.returncode == 0 else result.stderr or result.stdout
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = text.strip()
    return result.returncode == 0, value


def live_cameras() -> list[str]:
    worked, cameras = rua("camera", "list")
    if not worked or not isinstance(cameras, list):
        return []
    return [camera["name"] for camera in cameras if camera.get("available")]


def open_file(path: Path) -> bool:
    system = platform.system()
    if system == "Darwin":
        command = ["open", str(path)]
    elif "microsoft" in platform.release().lower() and shutil.which("wslview"):
        command = ["wslview", str(path)]
    elif shutil.which("xdg-open"):
        command = ["xdg-open", str(path)]
    else:
        return False
    return subprocess.run(command, capture_output=True).returncode == 0


def explain_refusal(error: object) -> str:
    detail = error.get("error", {}) if isinstance(error, dict) else {}
    status = detail.get("status") or detail.get("http_status")
    message = detail.get("detail") or str(error)
    if "LiveKit" in message or status == 409:
        return (
            f"the server refused the invite ({message})\n"
            "phone: This server has live video (LiveKit) switched off, so it can't take a phone.\n"
            "phone: Our simulator is like this: use its sim_overview and sim_wrist cameras.\n"
            "phone: On the event's arm, check you selected it: uv run rua doctor"
        )
    if status in (401, 403):
        return f"the server refused us (HTTP {status}). Sign in first: uv run rua auth login"
    return f"could not create the invite ({message})"


def save_frame(name: str) -> Path | None:
    OUT.mkdir(exist_ok=True)
    frame = OUT / f"{name}-check.jpg"
    worked, _ = rua("camera", "snapshot", name, "--out", str(frame))
    return frame if worked and frame.exists() else None


def finish(name: str, show: bool) -> int:
    frame = save_frame(name)
    if frame is None:
        print(f"phone: {name} is live, but saving a frame failed. Try: uv run rua camera list")
        return 1
    print(f"phone: {name} is live. A frame is saved at {frame.relative_to(REPO)}")
    print("phone: look at it to check the view covers the whole work area.")
    if show:
        open_file(frame)
    print(f"phone: to make our code use it, put CAMERA_OVERHEAD={name} in .env")
    print(f"phone: (or CAMERA_WRIST={name} if this phone is the close-up view).")
    print("phone: keep the phone unlocked, on power and on that page.")
    print("phone: the invite lasts one hour. If the feed drops, run this again.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Use a phone as a RUA camera.")
    parser.add_argument("name", nargs="?", default="overhead", help="camera name")
    parser.add_argument("--new", action="store_true", help="make a new invite even if live")
    parser.add_argument("--link", action="store_true", help="also print the secret invite link")
    parser.add_argument("--no-open", action="store_true", help="don't open files on screen")
    options = parser.parse_args()
    name = options.name

    if not re.fullmatch(r"[a-z0-9_]{1,40}", name) or name.startswith("sim_"):
        print("phone: the name must be 1 to 40 lowercase letters, digits or underscores,")
        print('phone: and must not start with "sim_". Example: overhead')
        return 2

    from hebbian_rua.client.environment import load_environment

    load_environment()

    if name in live_cameras() and not options.new:
        print(f"phone: a camera named {name} is already streaming. Pass --new to replace it.")
        return finish(name, show=not options.no_open)

    worked, invite = rua("camera", "invite", name, "--raw")
    if not worked or not isinstance(invite, dict) or "url" not in invite:
        print(f"phone: {explain_refusal(invite)}")
        return 1

    OUT.mkdir(exist_ok=True)
    page = OUT / f"phone-{name}-invite.html"
    qr = invite.get("qr_code_image", "")
    try:
        shown = False
        if qr.startswith(QR_PREFIX):
            page.write_text(PAGE.format(name=html.escape(name), qr=html.escape(qr, quote=True)))
            shown = (not options.no_open) and open_file(page)
            if shown:
                print(f'phone: a QR code for camera "{name}" is open in your browser. Scan it now.')
            else:
                print(f"phone: open this file in a browser and scan the QR code: {page}")
        if options.link or not qr.startswith(QR_PREFIX):
            print(f"phone: secret link, open it on the phone (don't share it): {invite['url']}")
        print("phone: on the phone, tap Start streaming and allow the camera.")

        waited = 0
        while waited < WAIT_SECONDS:
            if name in live_cameras():
                return finish(name, show=not options.no_open)
            time.sleep(2)
            waited += 2
            if waited % 20 == 0:
                print(f"phone: still waiting for {name} ({waited} s)...")
        print(f"phone: no feed from {name} after {WAIT_SECONDS} s. On the phone, check that")
        print("phone: camera access is allowed and the page says it is streaming, then run")
        print("phone: this again.")
        return 1
    finally:
        page.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
