"""The camera lane: read a USB camera plugged into this laptop, so GPT can look through it.

RUA only sees cameras plugged into the arm's own computer, and we don't control the
Raspberry Pi that runs the arm. So a camera on this laptop goes to GPT directly,
through this lane, and RUA never sees it.

Other lanes may call:

    names = devices()                       this laptop's cameras, by name
    with LaptopCamera() as camera:          the first camera that isn't built in
        jpeg = camera.snapshot()            a frame under a second old, as JPEG bytes
    LaptopCamera("logitech")                the camera whose name contains "logitech"

snapshot() raises CameraError when the camera has stopped sending pictures. It never
returns an old frame. One ffmpeg process keeps the camera open, so a snapshot is
instant instead of the 1.5 s it takes to open a camera.
"""

import re
import shutil
import subprocess
import threading
import time

FRAMES_PER_SECOND = 2  # how often we keep a frame. GPT looks every few seconds at most.
STALE_SECONDS = 2.0  # an older frame counts as a camera that stopped
WIDTH = 1280  # about the size of RUA's own camera frames
WARM_UP_FRAMES = 2  # the first frames are often dark while the camera adjusts
# Cameras that are part of this Mac or an iPhone, not a USB camera on the bench.
NOT_USB = ("macbook", "facetime", "iphone", "ipad", "desk view", "capture screen", "continuity")


_RESTART = threading.Lock()


class CameraError(Exception):
    """The camera can't give a picture. The message says what to check."""


def _ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path is None:
        raise CameraError("ffmpeg is not installed. Run: brew install ffmpeg")
    return path


def devices() -> list[str]:
    """The names of the cameras macOS sees, in ffmpeg's order."""
    listing = subprocess.run(
        [_ffmpeg(), "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
        capture_output=True,
        text=True,
        timeout=20,
    ).stderr
    names, video = [], False
    for line in listing.splitlines():
        if "video devices" in line:
            video = True
        elif "audio devices" in line:
            break
        elif video and (found := re.search(r"\] \[\d+\] (.+)$", line)):
            names.append(found.group(1).strip())
    return names


def find_device(match: str = "") -> str:
    """The camera whose name contains match, or with no match the first USB camera."""
    names = devices()
    have = ", ".join(names) or "none"
    if match:
        hits = [name for name in names if match.lower() in name.lower()]
        if not hits:
            raise CameraError(
                f'no camera on this laptop has "{match}" in its name (it has: {have})'
            )
        return hits[0]
    usb = [name for name in names if not any(word in name.lower() for word in NOT_USB)]
    if not usb:
        raise CameraError(
            f"no USB camera is plugged into this laptop (it has: {have}). Plug it in, or "
            "pick a camera by name with CAMERA_OVERHEAD=laptop:NAME"
        )
    return usb[0]


def _mode(name: str) -> list[str]:
    """ffmpeg options for a landscape mode about 720p that the camera supports."""
    # Ask for a frame rate no camera has. ffmpeg then lists the modes the camera does have.
    answer = subprocess.run(
        [_ffmpeg(), "-hide_banner", "-f", "avfoundation", "-framerate", "1.234"]
        + ["-i", f"{name}:none", "-frames:v", "1", "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=20,
    ).stderr
    modes = [
        (int(w), int(h), float(low), float(high))
        for w, h, low, high in re.findall(r"(\d+)x(\d+)@\[([\d.]+) ([\d.]+)\]fps", answer)
    ]
    if not modes:
        return []  # let ffmpeg choose
    landscape = [mode for mode in modes if mode[0] >= mode[1]] or modes
    usable = [mode for mode in landscape if mode[0] <= 1920] or landscape
    # The smallest mode at least 1280 wide (we scale it to 1280), else the biggest there is.
    wide = [mode for mode in usable if mode[0] >= WIDTH]
    area = lambda mode: mode[0] * mode[1]  # noqa: E731
    width, height = (min(wide, key=area) if wide else max(usable, key=area))[:2]
    rates = [(low, high) for w, h, low, high in modes if (w, h) == (width, height)]
    if any(low <= 30 <= high for low, high in rates):
        rate = 30.0
    else:
        rate = max(
            (high for low, high in rates if high <= 30), default=min(low for low, _ in rates)
        )
    return ["-framerate", f"{rate:g}", "-video_size", f"{width}x{height}"]


class LaptopCamera:
    """A USB camera on this laptop, kept open while in use. Close it when done."""

    def __init__(self, match: str = ""):
        self.match = match
        self.name: str | None = None
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._frame: bytes | None = None
        self._frame_time = 0.0
        self._frames = 0
        self._errors: list[str] = []

    def __enter__(self) -> "LaptopCamera":
        self.start()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def start(self, timeout: float = 10.0) -> None:
        """Open the camera and wait for its first good frames. Tries three times."""
        for attempt in range(3):
            try:
                return self._start(timeout)
            except CameraError:
                # An iPhone camera refuses to open for a few seconds after its last use
                # (20 Dec, 2:16 and 2:33 PM: "Selected pixel format is not supported").
                if attempt == 2:
                    raise
                time.sleep(3)

    def _start(self, timeout: float) -> None:
        self.close()
        self.name = find_device(self.match)
        command = [
            _ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "avfoundation", *_mode(self.name), "-i", f"{self.name}:none",
            "-vf", f"fps={FRAMES_PER_SECOND},scale='min({WIDTH},iw)':-2",
            "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "-",
        ]  # fmt: skip
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._process, self._errors = process, []
        threading.Thread(target=self._read_frames, args=(process,), daemon=True).start()
        threading.Thread(target=self._read_errors, args=(process,), daemon=True).start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and process.poll() is None:
            if self._frames > WARM_UP_FRAMES:
                return
            time.sleep(0.1)
        detail = " ".join(self._errors[-3:]) or "no frames came"
        self.close()
        raise CameraError(
            f'camera "{self.name}" sent no picture ({detail}). If macOS asked for camera '
            "access, allow it for this terminal app, then try again."
        )

    def snapshot(self) -> bytes:
        """A JPEG under a second old. Reopens the camera once if it stopped."""
        if not self._fresh():
            with _RESTART:  # two readers must not reopen the camera at the same moment
                if not self._fresh():
                    self.start()  # unplugged and back, or ffmpeg stopped: raises CameraError
        with self._lock:
            return self._frame

    def close(self) -> None:
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        with self._lock:
            self._frame, self._frames = None, 0

    def _fresh(self) -> bool:
        with self._lock:
            age = time.monotonic() - self._frame_time
            running = self._process is not None and self._process.poll() is None
            return running and self._frame is not None and age <= STALE_SECONDS

    def _read_frames(self, process: subprocess.Popen) -> None:
        # ffmpeg writes whole JPEGs back to back. Each runs from FFD8 to FFD9.
        buffer = b""
        while chunk := process.stdout.read1(65536):
            buffer += chunk
            while (start := buffer.find(b"\xff\xd8")) >= 0:
                end = buffer.find(b"\xff\xd9", start + 2)
                if end < 0:
                    break
                frame, buffer = buffer[start : end + 2], buffer[end + 2 :]
                with self._lock:
                    if process is self._process:
                        self._frame, self._frame_time = frame, time.monotonic()
                        self._frames += 1
            if start < 0:
                buffer = buffer[-1:]

    def _read_errors(self, process: subprocess.Popen) -> None:
        for line in process.stderr:
            text = line.decode(errors="replace").strip()
            if text and not re.fullmatch(r"\[avfoundation @ \w+\]\s+\w+", text):
                self._errors.append(text)  # skip ffmpeg's list of pixel formats
