# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status

No code yet. There are no build, lint or test commands. Add them here once the scaffold exists.

This repo is for "Project X", our team's entry to the Physical AI Hackathon on Sun 20 Dec 2026 (Lorong AI, Singapore). For the full background, read `context-19-dec-26.md`. The team's live brief is the source of truth and changes over time: https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2 (tabs "Brief" and "Judge stress test").

## Hard constraints

- Use only Hebbian's RUA SDK (https://github.com/Hebbian-Robotics/rua) and OpenAI models. Don't add other model providers. Don't add Supabase or other services either: the event doesn't require them.
- Code freezes at 3:30 PM on Sunday, and everything is due at 5:00 PM. Pick the simple option that works every time over the clever one that works sometimes.
- The repo goes public at submission, and judges can see commit dates. Keep the history honest and readable.
- All 4 teammates commit here through Codex. Codex reads `AGENTS.md`, not this file.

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

- Install the Python SDK with `uv add hebbian-rua` (Python 3.12+). The PyPI package called `rua` is a different project. RUA changes daily, so pin the SDK version that matches the server we're given.
- RUA also has TypeScript and Rust SDKs. We haven't picked a language. RUA's OpenAI example is in Python and uses `OpenAIRobotTools` with the Responses API.
- Prebuilt wheels: Linux x86-64 and ARM64 (glibc 2.39+), and macOS 14+ on Apple Silicon. Windows needs WSL2.
- **Layers:** our GPT agent plans. The RUA runtime checks and runs "jobs" (ordered steps) against live arm feedback. The motor controller moves the arm. Each run can be recorded (MCAP) and replayed in RUA's browser viewer.
- **Getting an arm:** hackathon arms probably come through Hebbian RUA Cloud. Sign in and pick one with `rua auth login`, `rua arms robots` and `rua select ROBOT_ID`. Then set `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN` (from `rua auth token`) for the agent, plus `OPENAI_API_KEY`.
- **No arm:** use RUA's MuJoCo simulator (`docs/simulation.md` in the RUA repo).
- **Starting points:** the reference agent is `examples/python/agent_quickstart.py` in the RUA repo. It takes `--provider openai` and one `--camera` flag per camera. `npx skills add Hebbian-Robotics/rua` installs RUA's coding-agent skills: `rua-setup` (connect to an arm) and `rua-sdk` (API help).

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
