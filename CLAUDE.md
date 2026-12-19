# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status

No code yet. There are no build, lint or test commands. Add them here once the scaffold exists.

This repo is for "Project X", our team's entry to the Physical AI Hackathon on Sun 20 Dec 2026 (Lorong AI, Singapore). For the full background, read `context-19-dec-26.md`. The team's live brief is the source of truth and changes over time: https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2 (tabs "Brief" and "Judge stress test").

## Hard constraints

- We must use Hebbian's RUA SDK (https://github.com/Hebbian-Robotics/rua) and OpenAI models. Don't add other model providers.
- Code freezes at 3:30 PM on Sunday, and everything is due at 5:00 PM. Pick the simple option that works every time over the clever one that works sometimes.
- The repo goes public at submission, and judges can see commit dates. Keep the history honest and readable.
- All 4 teammates commit here through Codex. Codex reads `AGENTS.md`, not this file.

## What we're building (planned)

A voice-controlled SO-101 arm for hardware and electronics engineers at their bench. The planned loop:

1. **Voice:** the OpenAI Realtime API turns speech into a request.
2. **See:** an overhead camera shows where things are on the bench. A wrist camera gives a close-up, first-person view.
3. **Plan and act:** GPT turns the request into steps and drives the arm through RUA's robot tools.
4. **Check:** GPT looks again through the cameras, confirms the step worked and retries if it didn't.
5. **Log:** every check is saved to Supabase.

In scope: a "check my joints" run on a staged board, a "show me closer" camera mode, fetching 2 or 3 known tools from fixed holders to a tray, and results saved in Supabase.
Out of scope: finding any item on a messy desk, handing items to a person, tracking the iron tip live, soldering next to the moving arm, and checking joints under chips.

Two things are still open: the main demo task, and the one sentence on what we add on top of RUA. Don't build a generic "do any task" agent. RUA already is one.

## RUA essentials

- RUA has a Rust server and Python, TypeScript and Rust SDKs. We haven't picked a language yet. RUA's OpenAI example is in Python (`uv add hebbian-rua`) and uses `OpenAIRobotTools` with the Responses API.
- Prebuilt installs need Linux x86-64 or macOS 14+ on Apple Silicon. Windows needs WSL2.
- Without an arm, use RUA's MuJoCo simulator (`docs/simulation.md` in the RUA repo).
- Settings come from environment variables: `RUA_API_URL`, `RUA_ROBOT`, `RUA_API_TOKEN` (for an assigned cloud arm, from `rua auth token`) and `OPENAI_API_KEY`.
- The reference agent is `examples/python/agent_quickstart.py` in the RUA repo. It takes `--provider openai` and one `--camera` flag per camera.
- `npx skills add Hebbian-Robotics/rua` installs RUA's coding-agent skills: `rua-setup` (connect to an arm) and `rua-sdk` (API help).

## Hardware limits that shape the code

- The SO-101 reaches about 50 cm and carries about 500 g. Plan for a working zone 15 to 40 cm from the base and tools under 200 g.
- The wrist camera is blocked once the gripper holds something, and it may not focus very close. The overhead camera is flat 2D, so it can't judge height.
- Every move goes through the model, so each step takes a few seconds. That's too slow for live tracking.
- A real arm can hurt someone. Check clearance, watch the first motions and keep the power cutoff within reach.
