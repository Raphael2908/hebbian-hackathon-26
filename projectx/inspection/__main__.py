"""Start only the local dashboard or an offline test. Never launch projectx.app."""

import argparse
import os
import subprocess

from .link.board_inspection import HOME, PACKAGE, PYTHON


def main():
    parser = argparse.ArgumentParser(description="Bowen's solder viewer")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Run saved-photo checks")
    mode.add_argument(
        "--app-test", action="store_true", help="Try the team's app with simulated hardware"
    )
    options = parser.parse_args()
    if not PYTHON.is_file() or not (PACKAGE / "viewer/weights/board.onnx").is_file():
        raise SystemExit(
            f"Unpack SolderCheck.zip and run sh setup.sh in {PACKAGE}. See projectx/inspection/README.md."
        )
    if options.app_test:
        from .rehearse import run

        run()
        return 0
    target = "check_setup.py" if options.verify else "viewer/station.py"
    env = dict(os.environ, SOLDER_ASSETS=str(PACKAGE / "viewer"))
    return subprocess.call([str(PYTHON), str(HOME / target)], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
