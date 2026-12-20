"""The demo: ask for something at the bench and the arm does it.

uv run python -m projectx.app                      type requests one at a time
uv run python -m projectx.app "check my joints"    one request, then quit
"""

import argparse
import asyncio
import sys
import threading
import time

from projectx.agent import Bench, Problem, connect


def show(line: str) -> None:
    print(f"    {line}", flush=True)


def ask(prompt: str) -> asyncio.Future:
    """Read one typed line without blocking the arm's connection."""
    loop = asyncio.get_running_loop()
    answer = loop.create_future()

    def read() -> None:
        try:
            text = input(prompt)
        except EOFError:
            text = ""
        try:
            loop.call_soon_threadsafe(answer.set_result, text)
        except RuntimeError:
            pass  # the app already quit

    threading.Thread(target=read, daemon=True).start()
    return answer


async def carry_out(bench: Bench, request: str) -> bool:
    started = time.monotonic()
    result = await bench.do(request, say=show)
    seconds = time.monotonic() - started
    mark = "DONE" if result.outcome == "succeeded" else result.outcome.upper()
    print(f"\n{mark} in {seconds:.0f} s: {result.reason}", flush=True)
    return result.outcome == "succeeded"


async def demo(options: argparse.Namespace) -> int:
    record = False if options.no_record else None
    async with connect(real_arm=options.real_arm, record=record, say=show) as bench:
        if options.request:
            return 0 if await carry_out(bench, " ".join(options.request)) else 1
        print("\nAsk for something at the bench. Press Enter on an empty line to quit.")
        while True:
            request = (await ask("\nYou: ")).strip()
            if not request:
                return 0
            await carry_out(bench, request)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.app",
        description="Project X: ask for something at the bench and the arm does it.",
    )
    parser.add_argument("request", nargs="*", help="one request. Leave it out to type several")
    parser.add_argument(
        "--real-arm",
        action="store_true",
        help="allow a real arm to move. Someone must be watching it",
    )
    parser.add_argument("--no-record", action="store_true", help="don't record the session")
    options = parser.parse_args()
    print("Project X")
    try:
        return asyncio.run(demo(options))
    except Problem as problem:
        print(f"\nCan't run: {problem}")
        return 1
    except KeyboardInterrupt:
        print("\nStopped by you.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
