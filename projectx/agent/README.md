# agent

Owner: Raphael2908 (Raphael)

GPT plans the steps for one spoken request and drives the arm through RUA's model tools (`run_job`, `preview_pose`, `observe_robot`, `stop`), plus our own `finish` tool. It looks through both cameras before it plans and again after every move.

## What other lanes may call

```python
from projectx.agent import Problem, Result, connect, run

result = await run("put the flux on the tray")  # one request, then the arm goes home

async with connect() as bench:  # several requests in one sitting
    result = await bench.do("show me the board up close", say=print)
```

- `Result` has `outcome` (`succeeded`, `failed`, `unknown` or `stopped`) and `reason`, a sentence for the person at the bench.
- `say` is called with one line of text for every step, so the caller can show progress.
- `Problem` is raised when a run can't start: no OpenAI key, a camera that isn't streaming, or a real arm without `real_arm=True`.
- `connect()` enables the arm. On the way out it sends the arm home and powers it off.
- `arm_session()` is the same connection without GPT: it checks for a real arm, enables the arm, gives `(client, arm_name)` and parks the arm on the way out. It needs no OpenAI key and no cameras. The `hold` lane uses it.

## Run it alone

```sh
uv run python -m projectx.agent "lift the gripper 5 cm and open it"
```

With `CAMERA_OVERHEAD=laptop` (or `laptop:NAME`), the overhead view comes from a USB camera plugged into this laptop, through the `camera` lane, because RUA only sees cameras on the arm's own computer. GPT gets a fresh frame from it at the start, after every move and whenever it calls `observe_robot`. Only `CAMERA_WRIST` then has to stream in RUA. RUA's recordings don't hold the laptop camera's frames, and RUA doesn't stop a job when it drops: the agent checks it before every look and stops the run instead.

It needs `OPENAI_API_KEY`, `CAMERA_OVERHEAD` and `CAMERA_WRIST` in `.env`, and an arm: the simulator (`./scripts/sim.sh`) or the real one. A real arm only moves with `--real-arm`, and only with a person watching it. The lane asks the server which it is: only our simulator reports a robot named `so101-mujoco`. Anything else counts as real, including the Raspberry Pi's server reached through a tunnel at `127.0.0.1`.

## To do

- Fill in `BENCH_LAYOUT` in `__init__.py` with the fixed spots on our bench, in mm.
- Add the `checks` lane's joint check as a tool, next to `finish`.
- The model is `gpt-6.3-astra`. Set `OPENAI_MODEL` in `.env` to try another.
