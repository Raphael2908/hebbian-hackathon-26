"""Run one request on the arm:  uv run python -m projectx.agent "lift the gripper 5 cm" """

import argparse
import asyncio
import sys

from projectx.agent import Problem, run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m projectx.agent",
        description="GPT carries out one request on the arm, then the arm goes home.",
    )
    parser.add_argument("request", nargs="+", help="what to do, in plain words")
    parser.add_argument(
        "--real-arm",
        action="store_true",
        help="allow a real arm to move. Someone must be watching it",
    )
    parser.add_argument("--no-record", action="store_true", help="don't record the session")
    options = parser.parse_args()
    try:
        result = asyncio.run(
            run(
                " ".join(options.request),
                real_arm=options.real_arm,
                record=False if options.no_record else None,
                say=lambda line: print(f"agent: {line}", flush=True),
            )
        )
    except Problem as problem:
        print(f"agent: can't run: {problem}")
        return 1
    except KeyboardInterrupt:
        print("agent: stopped by you.")
        return 130
    print(f"agent: {result.outcome}. {result.reason}")
    return 0 if result.outcome == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
