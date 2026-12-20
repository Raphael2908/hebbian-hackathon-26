# camera

Owner: Raphael2908 (Raphael)

Reads a USB camera plugged into this laptop, so GPT can look through it. We don't control the Raspberry Pi that runs the arm, so RUA only sees the cameras on the arm itself. The bench camera goes into the laptop instead, and this lane hands its pictures to the `agent` lane, which passes them to GPT next to RUA's own camera images.

It needs ffmpeg (`brew install ffmpeg`) and macOS camera access for the terminal app. macOS asks the first time.

## What other lanes may call

```python
from projectx.camera import CameraError, LaptopCamera, devices

with LaptopCamera() as camera:        # the first camera that isn't part of this Mac or an iPhone
    jpeg = camera.snapshot()          # JPEG bytes, under a second old, about 1280x720
LaptopCamera("logitech")              # or the camera whose name contains "logitech"
devices()                             # the names of the cameras macOS sees
```

- `snapshot()` never returns an old frame. If the camera stopped, it reopens it once, then raises `CameraError`.
- One ffmpeg process keeps the camera open and keeps 2 frames a second, so a snapshot is instant. Close the camera when done (the `with` block does it).

`projectx.camera.grid.draw(jpeg)` gives the same picture with a grid in the arm's own mm drawn on it, or `None` when `BENCH_MARKS` isn't set in `.env`. `to_mm(u, v, marks())` and `to_pixel(x, y, marks())` turn a pixel into a bench spot and back. `BENCH_MARKS` holds two marks on the bench, each as its pixel and its x and y in mm: `"330,118=172,-184; 343,408=379,-175"`. Try it on a saved picture with `uv run python -m projectx.camera.grid IN.jpg OUT.jpg`.

## Run it alone

```sh
uv run python -m projectx.camera                                  # list the cameras, -> marks the one we'd use
uv run python -m projectx.camera --out fixtures/overhead-bench.jpg   # save one frame from the USB camera
uv run python -m projectx.camera logitech --out FILE.jpg          # pick a camera by part of its name
```

## How the agent uses it

Put `CAMERA_OVERHEAD=laptop` in `.env`, or `CAMERA_OVERHEAD=laptop:NAME` to pick a camera by part of its name. The `agent` lane then shows GPT a fresh frame from this camera wherever it shows RUA's images: before it plans, after every move, and when GPT asks to look. `CAMERA_WRIST` stays a camera on the arm, read through RUA.

What RUA doesn't do for this camera, because it never sees it:

- RUA's recordings and execution traces don't hold its frames.
- RUA doesn't stop a job when it drops. The agent checks it before every look and stops the run instead.
- `observe_robot` with `source` `last_job_run` returns no frames from it.
