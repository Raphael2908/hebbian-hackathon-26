"""Lightweight adapter for Raph's existing app. Standard library only.

Owns no device. Reads the existing fresh bench JPEG callback. Calls screen.check
with the result. Never calls the arm, a speech model or the network.
"""

import asyncio
import base64
import contextlib
import inspect
import json
import os
import re
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
PACKAGE = (
    HOME
    if (HOME / "viewer/weights/board.onnx").is_file()
    else Path(os.getenv("SOLDER_HOME", str(Path.home() / "Downloads" / "SolderCheck")))
    .expanduser()
    .resolve()
)
PYTHON = PACKAGE / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
TRIGGERS = {"check my solder", "check joint", "check my joint", "check for me"}


def is_check(text):
    words = " ".join(re.findall("[a-z]+", text.lower()))
    return words.removeprefix("hey jarvis ") in TRIGGERS


class SolderLink:
    def __init__(self, *, rehearsal=False):
        self.rehearsal = rehearsal
        self.task = None
        self.process = None

    def cancel(self):
        # A later request must never receive the cancelled request's result.
        if self.task and not self.task.done():
            self.task.cancel()
            self._disconnect()

    def _disconnect(self):
        p, self.process = self.process, None
        if p and p.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                p.terminate()
        return p

    async def close(self):
        task = self.task
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        p = self._disconnect()
        if p:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(p.wait(), 1.5)

    def start(self, picture, screen, *, moving=False):
        """Call from the existing event loop. Never queue an inspection behind a move."""
        if moving:
            self._disconnect()
            screen.check("unclear", "Wait for the board to settle, then ask again.")
            return
        if self.task and not self.task.done():
            return
        self.task = asyncio.create_task(self._run(picture, screen))

    async def _run(self, picture, screen):
        try:
            async with asyncio.timeout(18):
                frames = []
                for attempt in range(4):
                    if attempt:
                        await asyncio.sleep(0.58)
                    jpeg = picture()
                    if inspect.isawaitable(jpeg):
                        jpeg = await jpeg
                    if jpeg and jpeg not in frames:
                        frames.append(jpeg)
                    if len(frames) == 3:
                        break
                if len(frames) < 2:
                    self._disconnect()
                    screen.check(
                        "unclear", "Need fresh, distinct overhead frames. Check the camera."
                    )
                    return
                result = await self.review(frames)
                screen.check(
                    result["kind"], result["text"], base64.b64decode(result["image"]) or None
                )
        except asyncio.CancelledError:
            self._disconnect()
            raise
        except Exception as exc:
            self._disconnect()
            print(f"Local inspection unavailable ({type(exc).__name__}).", file=sys.stderr)
            screen.check(
                "unclear",
                "Inspection unavailable. Check the overhead feed and run the offline test.",
            )

    async def review(self, frames):
        if not 2 <= len(frames) <= 3 or len(set(frames)) != len(frames):
            raise ValueError("Need two or three distinct frames.")
        if not self.process or self.process.returncode is not None:
            python = PYTHON
            if not python.is_file():
                raise FileNotFoundError("Run sh setup.sh first")
            # No API keys, project .env or app Python path needed by the local viewer.
            env = {
                k: v
                for k, v in os.environ.items()
                if k
                in {
                    "HOME",
                    "LANG",
                    "LC_ALL",
                    "PATH",
                    "TMP",
                    "TEMP",
                    "TMPDIR",
                    "USER",
                    "LOGNAME",
                    "SystemRoot",
                    "SYSTEMROOT",
                    "WINDIR",
                    "USERPROFILE",
                    "LOCALAPPDATA",
                    "APPDATA",
                    "QT_QPA_PLATFORM",
                    "DISPLAY",
                    "XDG_RUNTIME_DIR",
                    "WAYLAND_DISPLAY",
                    "__CF_USER_TEXT_ENCODING",
                }
            }
            env["SOLDER_ASSETS"] = str(PACKAGE / "viewer")
            self.process = await asyncio.create_subprocess_exec(
                str(python),
                "-I",
                "-u",
                str(HOME / "viewer" / "receive.py"),
                *(["--rehearsal"] if self.rehearsal else []),
                cwd=HOME,
                env=env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                limit=12 * 1024 * 1024,
            )
        p = self.process
        packet = [base64.b64encode(j).decode("ascii") for j in frames]
        p.stdin.write(json.dumps(packet).encode() + b"\n")
        await p.stdin.drain()
        line = await p.stdout.readline()
        if not line:
            raise EOFError("Viewer closed.")
        return json.loads(line)
