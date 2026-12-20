"""Check solder joints in photos, with no arm.

uv run python -m projectx.checks PHOTO.jpg [PHOTO2.jpg ...]    phone pictures or saved frames
uv run python -m projectx.checks --bench                         a fresh frame from the bench camera
uv run python -m projectx.checks --bench "iPhone Camera"         that camera, by part of its name
"""

import argparse
import asyncio
import sys
from pathlib import Path

from hebbian_rua.client.environment import load_environment

from projectx.agent import Problem
from projectx.checks import check_joints

MARKS = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "unclear": "UNCLEAR"}


def bench_frame(match: str) -> bytes:
    from projectx.camera import CameraError, LaptopCamera

    try:
        with LaptopCamera(match) as camera:
            return camera.snapshot()
    except CameraError as error:
        raise Problem(f"the bench camera can't be used: {error}")


async def check(options: argparse.Namespace) -> int:
    load_environment()
    photos = [Path(path).read_bytes() for path in options.photos]
    if options.bench is not None:
        photos.append(await asyncio.to_thread(bench_frame, options.bench))
    if not photos:
        raise Problem("give a photo, or --bench to use the bench camera")
    result = await check_joints(photos)
    print(f"\n{MARKS[result.verdict]}: {result.sentence}")
    for fault in result.faults:
        print(f"    {fault.kind}: {fault.where}")
    print(f"    ({result.joints_seen} joints judged, {result.seconds:.1f} s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.checks", description="Check solder joints in photos."
    )
    parser.add_argument("photos", nargs="*", help="JPEG photos of the solder side")
    parser.add_argument(
        "--bench",
        nargs="?",
        const="",
        default=None,
        help="add a fresh frame from the bench camera on this laptop, picked by part of its name",
    )
    options = parser.parse_args()
    try:
        return asyncio.run(check(options))
    except Problem as problem:
        print(f"\nCan't check: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
