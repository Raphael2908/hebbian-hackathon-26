"""Run the camera lane alone: list this laptop's cameras, or save one frame.

uv run python -m projectx.camera                            list the cameras
uv run python -m projectx.camera --out fixtures/NAME.jpg    save a frame from the USB camera
uv run python -m projectx.camera logitech --out FILE.jpg    pick a camera by part of its name
"""

import argparse
import sys
import time
from pathlib import Path

from projectx.camera import CameraError, LaptopCamera, devices, find_device


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m projectx.camera")
    parser.add_argument("match", nargs="?", default="", help="part of the camera's name")
    parser.add_argument("--out", type=Path, help="save one frame to this JPEG file")
    args = parser.parse_args()
    try:
        if args.out is None:
            names = devices()
            try:
                chosen = find_device(args.match)
            except CameraError as error:
                chosen = None
                print(f"camera: {error}")
            for name in names:
                print(f"camera: {'->' if name == chosen else '  '} {name}")
            if chosen:
                print(
                    f"camera: CAMERA_OVERHEAD=laptop{':' + args.match if args.match else ''} uses the one marked ->"
                )
            return 0
        started = time.monotonic()
        with LaptopCamera(args.match) as camera:
            jpeg = camera.snapshot()
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(jpeg)
            print(
                f"camera: saved {args.out} from {camera.name} "
                f"({len(jpeg) // 1024} KB, {time.monotonic() - started:.1f} s)"
            )
        return 0
    except CameraError as error:
        print(f"camera: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
