# AGENTS.md

Guidance for coding agents (Codex, Claude Code and others) working in this repository.

## Status

The dev environment is set up. There is no product code yet.

This repo is for "Project X", our team's entry to the Physical AI Hackathon on Sun 20 Dec 2026 (Lorong AI, Singapore). For the full background, read `context-19-dec-26.md`. The team's live brief is the source of truth and changes over time: https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2 (tabs "Brief" and "Judge stress test").

## Commands

Python is managed by [uv](https://docs.astral.sh/uv/). `README.md` has the full laptop setup.

| Task | Command |
| --- | --- |
| Install the pinned packages | `uv sync` |
| Check the SDK, the OpenAI key and the arm connection | `uv run scripts/check_env.py` |
| Start a simulated arm (needs a RUA checkout at `../rua`) | `./scripts/sim.sh` |
| Run RUA's command-line tool | `uv run rua ...` |
| Read the arm's state without moving it | `uv run rua state` |
| Compare our SDK version with the server's | `uv run rua version --check-server` |
| List cameras, or save a frame | `uv run rua camera list`, `uv run rua camera snapshot NAME --out FILE.jpg` |
| Add a package | `uv add NAME`, then commit `pyproject.toml` and `uv.lock` |

There is no test suite or linter yet. Add their commands here when they exist.

Secrets go in `.env` (git ignores it). `.env.example` lists the variables: `OPENAI_API_KEY`, and for a cloud arm `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN`. The RUA SDK loads `.env` from the folder you run in with `hebbian_rua.client.environment.load_environment()`.

## Hard constraints

- Use only Hebbian's RUA SDK (https://github.com/Hebbian-Robotics/rua) and OpenAI models. Don't add other model providers. Don't add Supabase or other services either: the event doesn't require them.
- Code freezes at 3:30 PM on Sunday, and everything is due at 5:00 PM. Pick the simple option that works every time over the clever one that works sometimes.
- The repo goes public at submission, and judges can see commit dates. Keep the history honest and readable.
- All 4 teammates commit here through Codex, so someone else may have changed a file since you last read it.
- Never move the real arm without a person watching it. Reading state and cameras is always fine.

## What we're building (planned)

A voice-controlled SO-101 arm for hardware and electronics engineers at their bench. The planned loop:

1. **Voice:** an OpenAI speech model turns the spoken request into text. Which model isn't decided yet.
2. **See:** an overhead camera shows where things are on the bench. A wrist camera gives a close-up, first-person view.
3. **Plan and act:** GPT turns the request into steps and drives the arm through RUA's model tools.
4. **Check:** GPT looks again through the cameras, confirms the step worked and retries if it didn't.

In scope: a "check my joints" run on a staged board, a "show me closer" camera mode, and fetching 2 or 3 known tools from fixed holders to a tray.
Out of scope: finding any item on a messy desk, handing items to a person, tracking the iron tip live, soldering next to the moving arm, and checking joints under chips.

Two things are still open: the main demo task, and the one sentence on what we add on top of RUA. Don't build what RUA already does:

- a generic "do any task" agent
- logs of arm motion (RUA records an execution trace for every run)
- a plain "move the wrist camera in and look" step (RUA's own "Inspect Blocks" example does this)

Our add-on is the domain check, such as knowing what a good solder joint looks like.

## RUA essentials

- **Version:** we pin `hebbian-rua[openai]==0.3.0` in `pyproject.toml`. RUA releases almost daily and the SDK should match the server, so check with `uv run rua version --check-server` before changing the pin. The PyPI package called `rua` is a different project.
- **Language:** Python, through the pinned SDK. RUA's OpenAI adapter is `OpenAIRobotTools` in `hebbian_rua.client.llm.openai`, and it uses the Responses API.
- **RUA's own agent guides** are in `.agents/skills/` (`rua-sdk`, `rua-cli`, `rua-setup`). Read `rua-sdk` before writing SDK code. For anything deeper, read the RUA docs at the `v0.3.0` tag, or the checkout at `../rua` if it exists.
- **Layers:** our GPT agent plans. The RUA runtime checks and runs "jobs" (ordered steps) against live arm feedback. The motor controller moves the arm. Each run can be recorded (MCAP) and replayed in RUA's browser viewer.
- **Sessions:** connect before enabling an arm or moving it, and disable the arm and disconnect when done. In Python that's `async with RuaClient() as client, client.session():`. Sessions are recorded unless you pass `record=False`.
- **Real arm:** hackathon arms come through Hebbian RUA Cloud. `README.md` has the sign-in steps. The `rua` command remembers the sign-in, but the SDK needs `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN`.
- **No arm:** `./scripts/sim.sh` starts a simulated SO-101 at `http://127.0.0.1:8792`, the default when `RUA_API_URL` isn't set. Its cameras are `sim_overview` and `sim_wrist`. Real camera names will differ, so never hard-code them.
- **Reference agent:** `examples/python/agent_quickstart.py` in the RUA repo. It takes `--provider openai` and one `--camera` flag per camera, and defaults to the model `gpt-6.3-astra`.

### Model tools

| Tool | What it does |
| --- | --- |
| `run_job` | Moves to positions or joint angles, sets the gripper, passes through waypoints |
| `preview_pose` | Checks whether a pose is reachable, without moving |
| `observe_robot` | Returns fresh state and camera images, or images sampled during the last job |
| `stop` | Holds the arm in place |
| `rehome` | Off by default |

The model works in mm and degrees. A job can end as completed, limited, stopped_short, tripped, timed_out or faulted. Handle every outcome, not just completed.

## Limits that shape the code

**RUA**

- RUA only checks for self-collision and the table plane. It doesn't know about objects on the bench, so keep boards and tools in fixed, known spots.
- The tool position is a fixed point in the tool frame, not the fingertips.
- A gripper that stops short doesn't prove it grasped anything. Confirm with a camera.
- Camera frames aren't synced with arm state, so an image may not show the arm's current pose.

**Hardware**

- The SO-101 reaches about 50 cm and carries about 500 g. Plan for a working zone 15 to 40 cm from the base and tools under 200 g.
- The wrist camera is blocked once the gripper holds something, and it may not focus very close. The overhead camera is flat 2D, so it can't judge height.
- Every move goes through the model, so each step takes a few seconds. That's too slow for live tracking.
- A real arm can hurt someone. Check clearance, watch the first motions and keep the power cutoff within reach.
