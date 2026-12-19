# Project X: hackathon handoff

Last updated: Sat 19 Dec 2026, 5:25 PM SGT. Hackathon is Sun 20 Dec 2026.

## Where things stand

- The live team doc is the source of truth: [Hackathon brief: Project X](https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2). It has two tabs, "Brief" and "Judge stress test". The team edits it, so read it again before relying on this summary.
- The idea and roles are agreed. Coding has not started.
- **Next step:** settle (1) one sentence on what we add on top of RUA and (2) a main demo task judges haven't seen. Then start the initial code.

## Team and roles

| Person | Background | Role |
| --- | --- | --- |
| Raphael (the user) | Computer science, Y2 | Code lead: agent loop, RUA tools, voice. Helps Bowen with media |
| Xie Quan | Maths, Y3 | Slides for the 3-minute pitch |
| Theo | Mech eng, Y3 | The arm: camera placement, test zone, soldering setup |
| Bowen | Mech eng, Y2 | The arm (with Theo). Media: LinkedIn post, X post, 1-minute YouTube video |

Everyone contributes code to one GitHub repo through Codex.

## Event essentials

- Sun 20 Dec, 9 AM to 7 PM, Lorong AI @ one-north. Teams of exactly 4. Each team gets an SO-101 arm.
- Must use Hebbian's RUA SDK and OpenAI models.
- Hard submission deadline 5:00 PM: team one-liner, LinkedIn and X posts with the 1-minute video, public YouTube video, GitHub repo. Wrong format may be voided.
- 6:00 PM finals for the top 5: 3-minute pitch plus 2-minute Q and A. Winners at 7:00 PM.
- Judging: Innovation, Reliability, X Factor ("above and beyond"), Style ("did the room gasp?").
- Our Sunday plan: arm setup 10:30 to 1:00, build end to end until 3:30, code freeze and practice 3:30 to 4:15, video and submission 4:15 to 5:00.

## The idea

- **What it is:** a voice-controlled SO-101 arm for hardware and electronics engineers at their bench. A top-down camera shows where things are, and a wrist camera gives a close-up, first-person view. GPT turns a spoken request into steps, drives the arm through RUA, then checks the result through the cameras and retries if needed.
- **Name:** "Project X" for now. The team doesn't want to name it yet.
- **Demo task:** not picked yet, on purpose. It will be chosen once the team sees the hardware. Ideas: checking solder joints, fetching a tool, moving the camera in for a closer look. A good task needs both camera views and ties back to the story.
- **Story:** software engineers got their AI boost from coding agents like Codex, and now it's hardware engineers' turn. The opening uses Theo's bench-heavy work (CubeSat payload mounts, a thrust test stand, 10,000+ borescope images at ST Aerospace Engines) as the hook. A draft script is in the brief.
- **Who pays (pitch):** high-reliability electronics benches. Ranked: aerospace and defense incl. avionics repair, AI server and GPU board repair, medical devices, high-mix low-volume contract manufacturers (first customers), wire harness assembly. Singapore does about 10% of global aircraft maintenance output. A benchtop inspection machine costs about $50,000 against a $230 arm kit. A human stays the final inspector.

## Decisions so far

- Not building a generic "do any task" agent, because RUA already is one.
- The demo plan stays general until we see the setup.
- The "GPT joint test" from the brief was dropped as not needed.
- The pitch says "coding agents like Codex" and leaves out Claude Code, since OpenAI is a sponsor and judge.
- Not using Supabase. Only RUA and OpenAI models are required.

## Hardware and SDK facts

- SO-101: about 50 cm reach, about 500 g payload (less at full stretch or with hot servos), 5 joints plus a gripper. Working estimates: a useful zone of 15 to 40 cm from the base, tools under about 200 g.
- Wrist camera: first-person view, blocked once it holds something, and may not focus very close. Top-down camera: flat 2D, so it can't judge height or react to moving hands. Each command goes through the model, so a few seconds per move.
- RUA: Rust server plus Python, TypeScript and Rust SDKs. The OpenAI adapter is `OpenAIRobotTools`, and the example uses the Responses API. Install with `uv add hebbian-rua` (Python 3.12+). Not `rua`: that name on PyPI is a different project by HUD. Prebuilt wheels for Linux x86-64 and ARM64 (glibc 2.39+) and macOS 14+ on Apple Silicon. Windows needs WSL2. MuJoCo simulator for testing without an arm. Repo: https://github.com/Hebbian-Robotics/rua (still changing daily, last commit 19 Dec 3:44 PM, so pin a version that matches the server).
- RUA layers: our agent (GPT) plans, the RUA runtime checks and runs "jobs" (ordered steps) using live arm feedback, the motor controller moves the arm. Every run leaves an execution trace and can be recorded (MCAP) and replayed in the browser viewer.
- Model tools: `run_job` (move to positions or joint angles, set the gripper, pass through waypoints), `preview_pose` (check if a pose is reachable without moving), `observe_robot` (fresh state and camera images, or images sampled during the last job), `stop` (hold in place), `rehome` (off by default). The model sees mm and degrees. Outcomes include completed, limited, stopped_short, tripped, timed_out, faulted.
- RUA limits: no collision check against objects on the bench (only self-collision and the table plane). Tool position is a set tool-frame point, not the fingertips. A gripper that stops short does not prove a grasp. Camera frames are not synced with arm state.
- Hackathon arms are probably assigned through Hebbian RUA Cloud: `rua auth login`, `rua arms robots`, `rua select ROBOT_ID`, then set `RUA_API_URL`, `RUA_ROBOT`, `RUA_API_TOKEN` for the agent.
- Overlap warning: Hebbian's own "Inspect Blocks" example already moves a wrist camera in to inspect a scene and answers yes or no by nodding. RUA already logs traces. Our add-on must be the domain check (what a good solder joint looks like), not motion logs or a plain "look closer" move.

## Judge stress test (summary)

- **Verdict:** strong on story and on who pays, weakest on novelty. Voice-controlled desk arms and defect sorting are common SO-101 hackathon demos, and Hebbian's own demo sorts nuts.
- **Overlap risk:** judges from Neuromorphic (YC S26) sell robots run through plain language (Slack, email, phone), starting with wet labs. Planned answer: they put robots into labs for lab teams, while we build for hardware engineers at their own bench, and we're the users. Don't knock their product.
- **Other judge angles:** Praxis Robotics (real work turned into robot training data), Daqstra (test tools for physical R&D that log every run), OpenAI (which models and why), Hebbian (what we add beyond RUA), Supabase and Microsoft AI (what we store and why).
- **Strong answers today:** who pays, and "isn't the SO-101 a toy?" (the arm is a stand-in, the software is the product).
- **Weak or missing:** what we add on top of RUA, what's new about the demo (no answer yet), live reliability, naming the OpenAI models, what happens when GPT is wrong, and latency.

## Open to-dos

- Write one sentence on what we add on top of RUA. It must be the domain check (what a good solder joint looks like), with a check-and-retry step built on it. Not a plain "look closer" move or a task log: see the overlap warning above.
- Pick a main demo task judges haven't seen, ideally one that only works because the wrist camera sees a detail the top camera can't.
- Keep a simpler live backup task, not only a backup video.
- Name the OpenAI models for voice, vision and planning, and check what the credits cover.
- Ask on Discord: can we bring pre-written code, which wrist camera model and how close it focuses, can we bring our own overhead camera, is live soldering allowed.
- Check that at least 2 laptops run RUA. Read the RUA quickstart. Set up the GitHub repo and keep the commit history honest.
