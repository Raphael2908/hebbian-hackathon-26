"""Hear what the microphone hears, one phrase at a time. No arm needed.

uv run python -m projectx.voice                  print each phrase as text. Ctrl+C quits
uv run python -m projectx.voice --list           the microphones macOS sees
uv run python -m projectx.voice --mic NAME       pick a microphone by part of its name
uv run python -m projectx.voice --file FILE      play a recording in place of the microphone
uv run python -m projectx.voice --cut-only       only show where phrases start and end. Needs no OpenAI key
"""

import argparse
import asyncio
import contextlib
import sys
import time

from projectx.voice import (
    RATE,
    Cutter,
    VoiceError,
    find_microphone,
    microphones,
    phrases,
    sound,
)


async def cut_only(options: argparse.Namespace) -> None:
    """Show how loud the room is and where each phrase ends, to set up a microphone."""
    cutter = Cutter()
    started = shown = time.monotonic()
    loudest = count = 0
    async with contextlib.aclosing(sound(options.mic, options.file)) as frames:
        async for frame in frames:
            phrase = cutter.feed(frame)
            loudest = max(loudest, cutter.level)
            now = time.monotonic()
            if phrase:
                count += 1
                seconds = len(phrase) / 2 / RATE
                print(f"{now - started:5.1f} s  phrase {count}: {seconds:.1f} s long", flush=True)
            elif now - shown >= 1:
                state = "someone is speaking" if cutter.speaking else "quiet"
                print(
                    f"{now - started:5.1f} s  room {cutter.room:5.0f}, loudest {loudest:5.0f}"
                    f" (a voice must pass {max(200, cutter.room * 3):.0f}): {state}",
                    flush=True,
                )
                shown, loudest = now, 0
            if options.seconds and now - started >= options.seconds:
                break
    if cutter.end():
        count += 1
        print(f"       phrase {count}: cut short at the end")
    print(f"{count} phrase(s) in {time.monotonic() - started:.0f} s")


async def listen(options: argparse.Namespace) -> None:
    started = time.monotonic()
    async with contextlib.aclosing(phrases(options.mic, file=options.file)) as heard:
        async for text in heard:
            print(f'{time.monotonic() - started:5.1f} s  "{text}"', flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.voice", description="Speech from the microphone, as text."
    )
    parser.add_argument("--list", action="store_true", help="list the microphones and quit")
    parser.add_argument("--mic", default="", help="part of a microphone's name")
    parser.add_argument("--file", default="", help="a recording to play, not the microphone")
    parser.add_argument("--cut-only", action="store_true", help="show the phrases, no text")
    parser.add_argument("--seconds", type=float, default=0, help="with --cut-only: stop after")
    options = parser.parse_args()
    try:
        if options.list:
            chosen = find_microphone(options.mic)
            for name in microphones():
                print(("-> " if name == chosen else "   ") + name)
            return 0
        if not options.file:
            print(f"listening on: {find_microphone(options.mic)}. Ctrl+C quits.", flush=True)
        asyncio.run(cut_only(options) if options.cut_only else listen(options))
    except VoiceError as error:
        print(f"voice: {error}")
        return 1
    except KeyboardInterrupt:
        print("\nStopped by you.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
