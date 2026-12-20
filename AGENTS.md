# AGENTS.md

Guidance for coding agents (Codex, Claude Code and others) working in this repository.

## Status

Bowen's local solder detector (`projectx/inspection/`, [Bowen's handoff](projectx/inspection/README.md)) is on `main` since 2:50 PM, at Raphael's request. With `SOLDER_LOCAL=1`, "I'm done" sends the top-down frames to it instead of GPT, and falls back to GPT if it is missing or fails. It runs a model from Hugging Face on the laptop, which bends the OpenAI-only rule below: Raphael's call, 2:49 PM. Its weights and photos come in SolderCheck.zip from Bowen and stay out of Git.

**Taking over? Read `TODO.md` next.** It lists what works, what the full test is and what to do, in order.

The dev environment is set up, and the real arm answers through RUA Cloud. Five lanes exist: `agent`, `app`, `camera`, `hold` and `voice`. Four people work here at once from four laptops, each with their own coding agent, so read "Working in parallel" before you change anything.

This repo is for **Grippy**, our team's entry to the Physical AI Hackathon on Sun 20 Dec 2026 (Lorong AI, Singapore). It was called "Project X" until 3:15 PM that day, and the Python package keeps that first name: `projectx`. Older docs, such as `context-19-dec-26.md`, still say Project X. For the full background, read `context-19-dec-26.md`. The team's live brief is the source of truth and changes over time: https://claude.ai/artifact/GynFZNb39Gvq7VVaYhm3k2 (tabs "Brief" and "Judge stress test").

## Working in parallel

Speed matters more than polish. Almost all of the build happens on Sunday between 1:00 PM and the 4:30 PM code freeze.

### The loop for every agent

1. Run `./scripts/sync.sh` to get the team's latest work.
2. Change files only in your lane (see below).
3. Run `./scripts/sync.sh "what changed"` as soon as something works. Sync small and often, at least every 20 minutes.

`scripts/sync.sh` formats and quick-checks the Python files you changed, commits, pulls the team's work and pushes to `main`. It takes a few seconds. The message is one short sentence saying what changed. It can have more lines after that, so keep any credit lines your tool normally adds to commits. Use it instead of `git pull` and `git push`. When it stops, it prints what to do next. Follow that, and don't work around it.

### Lanes

A lane is one folder under `projectx/` with one owner. Lanes are how four agents avoid editing the same file.

- Only the owner's agents change files in a lane.
- A lane's `README.md` is its contract. It names the owner, says what the lane does, lists the functions other lanes may call and says how to run the lane alone. Other lanes import only those functions.
- Every lane runs alone with `uv run python -m projectx.LANE`, so its owner can build and try it without waiting for anyone. If the lane needs an input, such as an image or a sentence, take it as a command-line argument and show the full command in the lane's README.
- To start a lane, create `projectx/LANE/` with `__init__.py`, `__main__.py` and `README.md`, put the owner's name in the README (the human's name, as in `git config user.name`), and sync right away. The first one on `main` owns it.
- If you need a change in someone else's lane, tell your human. Don't edit it.

These lanes are a suggestion taken from the planned loop. The team can change them. Owners aren't listed here, so that claiming a lane never clashes with another edit. To see who owns what, run `head -4 projectx/*/README.md`.

| Lane | What it does | Needs the arm? |
| --- | --- | --- |
| `voice` | Turns speech from the laptop's microphone into text, one phrase at a time | No |
| `agent` | GPT plans the steps and drives the arm through RUA's tools | Yes, or the simulator |
| `checks` | The domain check on a camera image, such as a solder joint | No. Use frames saved in `fixtures/` |
| `app` | Wires the lanes into the demo and shows results on screen | Yes, for the full run |
| `camera` | Reads the USB camera plugged into this laptop and hands its frames to the agent | No |
| `hold` | The arm grips a part the engineer hands it and holds it still for soldering. No GPT | Yes, or the simulator |

### Shared files

`pyproject.toml`, `uv.lock`, `AGENTS.md`, `README.md` and `projectx/__init__.py` belong to everyone. Keep a change to them to a few lines and sync straight away. Add packages only with `uv add NAME`.

`fixtures/` is shared too. Anyone may add a file to it. Don't change or delete a file someone else added.

### One arm

Only one laptop drives the real arm at a time, and the person standing at the arm decides which. Never enable or move the real arm unless your human asks for it in this session. Reading state and cameras is always fine. Everyone else builds against `fixtures/` or the simulator.

### Two agents on one laptop

Give each agent its own copy of the repo with `./scripts/worktree.sh NAME`. Two agents in one folder overwrite each other's files.

### Speed rules

- Build the smallest thing that works for the demo. Hard-code what is fixed on the day.
- Don't write tests, type checks, refactors or new abstractions unless your human asks.
- Don't start anything that takes over 30 seconds (a build, a big install, the simulator) without asking.
- Never force-push, run `git reset --hard`, rewrite history or commit `.env`.
- If your tool's sandbox blocks `scripts/sync.sh` (it needs the network and git), ask your human to approve it.

## Commands

Python is managed by [uv](https://docs.astral.sh/uv/). `README.md` has the full laptop setup.

| Task | Command |
| --- | --- |
| Catch an agent up on the latest work, every doc and the open to-dos | `/kt TASK` in Claude Code, `$kt TASK` in Codex |
| Get the team's work, or save and share yours | `./scripts/sync.sh`, `./scripts/sync.sh "what changed"` |
| Install the pinned packages | `uv sync` |
| Run one lane alone | `uv run python -m projectx.LANE` |
| Print what the microphone hears | `uv run python -m projectx.voice` |
| Say the hold commands to the arm, not type them | `uv run python -m projectx.hold --voice` |
| Give a second agent on this laptop its own copy | `./scripts/worktree.sh NAME` |
| Check the SDK, the OpenAI key and the arm connection | `uv run scripts/check_env.py` |
| Start a simulated arm (needs a RUA checkout at `../rua`) | `./scripts/sim.sh` |
| Start it with our bench: a holder and a part the arm can grip | `./scripts/sim.sh bench` |
| Try the hold on the bench simulator, and measure it | `uv run python -m projectx.hold --sim-part` |
| Run RUA's command-line tool | `uv run rua ...` |
| Read the arm's state without moving it | `uv run rua state` |
| Compare our SDK version with the server's | `uv run rua version --check-server` |
| List cameras, or save a frame | `uv run rua camera list`, `uv run rua camera snapshot NAME --out FILE.jpg` |
| Add a package | `uv add NAME`, then sync |
| Save a camera frame for work without the arm | `uv run rua camera snapshot NAME --out fixtures/FILE.jpg` |
| Add a phone as a camera (a person must scan the QR code) | `uv run scripts/phone_camera.py [NAME]` |
| Reach the Raspberry Pi's RUA server through an SSH tunnel (needs a Pi login) | `./scripts/pi_tunnel.sh USER@PI_ADDRESS` |
| Run one command against the real arm in RUA Cloud (after `uv run rua auth login`) | `./scripts/real_arm.sh COMMAND...` |
| Open and close the real arm's jaws, and nothing else. Only when your human asks | `./scripts/real_arm.sh uv run python -m projectx.hold --jaws-only --real-arm` |

There is no test suite, on purpose. The only check is the quick one inside `scripts/sync.sh` (`uv run ruff check`), which catches syntax errors and undefined names in the files you changed.

Secrets go in `.env` (git ignores it). `.env.example` lists the variables: `OPENAI_API_KEY`, and for a cloud arm `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN`. The RUA SDK loads `.env` from the folder you run in with `hebbian_rua.client.environment.load_environment()`.

## Hard constraints

- Use only Hebbian's RUA SDK (https://github.com/Hebbian-Robotics/rua) and OpenAI models. Don't add other model providers. Don't add Supabase or other services either: the event doesn't require them.
- Code freezes at 4:30 PM on Sunday (Raphael moved it from 3:30 PM at 3:31 PM), and everything is due at 5:00 PM. Pick the simple option that works every time over the clever one that works sometimes.
- The repo goes public at submission, and judges can see commit dates. Keep the history honest and readable.
- Never move the real arm without a person watching it.

## What we're building (planned)

A voice-controlled SO-101 arm for hardware and electronics engineers at their bench. The planned loop:

1. **Voice:** OpenAI's `gpt-transcribe` turns each spoken phrase into text. The `voice` lane does this.
2. **See:** an overhead camera shows where things are on the bench. A wrist camera gives a close-up, first-person view.
3. **Plan and act:** GPT turns the request into steps and drives the arm through RUA's model tools.
4. **Check:** GPT looks again through the cameras, confirms the step worked and retries if it didn't.

In scope: a "check my joints" run on a staged board, a "show me closer" camera mode, and fetching 2 or 3 known tools from fixed holders to a tray.
**The demo we are going for (20 Dec): the arm as the engineer's third hand. Read `use-case-20-dec-26.md` first.** The engineer says "hold this" and the arm holds a small board while they solder it. On "closer to me" or "lower" it moves the board by a distance GPT picks, on "I'm done" or "check for me" it shows the board to a camera and we check the joints for gaps, bridges and too much solder, on "put it down" it lowers the board to the bench and lets go, and on "let go" it opens the jaws where they are (Raphael, 2:27 PM). "Stop" freezes it. The arm moves a held board only on a spoken command and holds only the component: the engineer keeps the iron and the solder. If something goes wrong, GPT tells the engineer on the app's screen. Stretch goal, the wow factor: the arm tidies the workstation afterwards.
Out of scope: finding any item on a messy desk, handing items to a person, tracking the iron tip live, soldering next to the moving arm, and checking joints under chips.

One thing is still open: the one sentence on what we add on top of RUA. Don't build what RUA already does:

- a generic "do any task" agent
- logs of arm motion (RUA records an execution trace for every run)
- a plain "move the wrist camera in and look" step (RUA's own "Inspect Blocks" example does this)

Our add-on is the domain check, such as knowing what a good solder joint looks like.

**What ran at 3:30 PM** (the freeze has since moved to 4:30 PM) (`TODO.md` has the details and Raphael's decisions): the engineer speaks in any words, and GPT (`gpt-6.3-astra`) picks a fixed move (grip, put down, let go, closer, further, lower, higher, left, right) and its distance in mm, up to 250, and the `hold` lane makes it as one move (since 2:39 PM). For anything else, GPT writes the whole move as a short script in one reply, acting on any plain request (since 2:37 PM), and the app runs it through the `hold` lane. Every pose is still asked of the arm first, at 30 degrees a second, and kept within 330 mm of the shoulder (`MOST_STRETCH_MM` in `projectx/hold/`), about 365 mm out at hold height. Since 2:58 PM GPT can also do a fist bump, high five, wave, nod, head shake or dance (Raphael: "I want the arm to be fun too"). "I'm done" lifts the board to the top-down camera for the joint check (`checks` lane). The engineer's page at http://127.0.0.1:8765/ shows the mic, the top-down picture, warnings and checks.

## RUA essentials

- **Version:** we pin `hebbian-rua[openai]==0.3.0` in `pyproject.toml`. RUA releases almost daily and the SDK should match the server, so check with `uv run rua version --check-server` before changing the pin. The PyPI package called `rua` is a different project.
- **Language:** Python, through the pinned SDK. RUA's OpenAI adapter is `OpenAIRobotTools` in `hebbian_rua.client.llm.openai`, and it uses the Responses API.
- **RUA's own agent guides** are in `.agents/skills/` (`rua-sdk`, `rua-cli`, `rua-setup`). Read `rua-sdk` before writing SDK code. For anything deeper, read the RUA docs at the `v0.3.0` tag, or the checkout at `../rua` if it exists.
- **Layers:** our GPT agent plans. The RUA runtime checks and runs "jobs" (ordered steps) against live arm feedback. The motor controller moves the arm. Each run can be recorded (MCAP) and replayed in RUA's browser viewer.
- **Sessions:** connect before enabling an arm or moving it, and disable the arm and disconnect when done. In Python that's `async with RuaClient() as client, client.session():`. Sessions are recorded unless you pass `record=False`.
- **Real arm:** it is plugged into a Raspberry Pi that runs RUA for it. RUA's server only takes calls from its own computer, so we reach it through Hebbian RUA Cloud, or through `./scripts/pi_tunnel.sh` if we have a login for the Pi. `README.md` has both. For the cloud, the `rua` command remembers the sign-in, but the SDK needs `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN`.
- **No arm:** `./scripts/sim.sh` starts a simulated SO-101 at `http://127.0.0.1:8792`, the default when `RUA_API_URL` isn't set. Its cameras are `sim_overview` and `sim_wrist`. `./scripts/sim.sh bench` adds a holder and a 20 mm part (`scripts/sim_bench.xml`), since RUA's own scene has nothing to grip.
- **Simulator or real arm?** A tunnel to the Pi puts the real arm at the simulator's address, so the address doesn't tell. `uv run scripts/check_env.py` says which one is there. `projectx.agent` asks the server too, and refuses a real arm without `--real-arm`. **The `rua` command and our Python code can point at different arms.** Once someone has run `rua auth login`, `uv run rua ...` talks to the real arm in the cloud. Python code still talks to the simulator until `.env` has `RUA_API_URL`. So `uv run rua state` can show the real arm while your code moves the simulated one, as happened on 20 Dec. The sign-in counts for every folder and every agent on that laptop. Sign out with `uv run rua auth logout` when done, or pass `RUA_API_URL=http://127.0.0.1:8792` to reach the simulator.
- **Reference agent:** `examples/python/agent_quickstart.py` in the RUA repo. It takes `--provider openai` and one `--camera` flag per camera, and defaults to the model `gpt-6.3-astra`.

### Cameras

- Never hard-code a camera name. Read the overhead view's name from `CAMERA_OVERHEAD` and the close-up view's from `CAMERA_WRIST`. Both are set in `.env`, and `scripts/check_env.py` checks that they are streaming.
- A camera can be a USB camera on the arm's server, a simulator view (`sim_...`) or a phone. `uv run scripts/phone_camera.py NAME` adds a phone: it shows a QR code that a person scans. The server needs live video (LiveKit) for that, which the simulator doesn't have.
- **Our bench camera is plugged into the laptop, not the arm's Raspberry Pi**, because we don't control the Pi. RUA can't see it. Set `CAMERA_OVERHEAD=laptop` (or `laptop:NAME`): the `camera` lane reads it with ffmpeg and the `agent` lane passes its frames to GPT next to RUA's images. `CAMERA_WRIST` stays a camera on the arm, read through RUA. RUA's recordings don't hold the laptop camera's frames.
- A phone feed is 720p at 15 frames a second, and it stops if the phone locks or its one-hour invite runs out. Before a run, check the camera is listed as available by `uv run rua camera list`. If a camera is missing, say so and stop. Don't carry on with an old frame.
- Invite links, QR codes and tokens are secrets. Never print, log or commit them.
- **The iPhone as the top-down camera:** its first frame after opening is black. At 2:16 PM on 20 Dec it gave no video for about 3 minutes (ffmpeg: "Selected pixel format (yuv420p) is not supported by the input device") and then came back. There is no fixed picture-to-mm scale: the stand got nudged at about 2:30 PM and a pick-up missed by 60 mm, so GPT measures from the jaws in each picture. `ZOOM_CENTRE` in `projectx/app/joint_check.py` still assumes the phone stays put.
- **Which way is "closer"**, confirmed by Raphael at 2:53 PM on 20 Dec: the engineer stands in front of the jaws, facing the arm. So "closer to me" is away from the base (+x), the engineer's left is the arm's right (-y), and their right is +y.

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
- **If the arm's controller goes offline, the arm loses torque and drops.** Both of the real arm's drop-outs on 20 Dec (3:02 PM, at 450 mm out, and 3:44:56 PM, at a modest 317 mm out and 197 mm up) end in RUA's session list with the reason "controller_offline". The controller's own traces (`rua debug traces`) show no motor over 47% load, 11.8 to 12.0 V and 33 to 38 C in the minutes before each. So the cause is the Raspberry Pi that runs the arm's controller, not the arm straining: the organiser confirmed it at about 3:54 PM, and Raphael said not to touch the arm until he says so. The `hold` lane still keeps the jaws within 330 mm of the shoulder (`MOST_STRETCH_MM`) and 370 mm out. That does no harm, so leave it. Keep the bench under the arm clear, and the power cutoff within reach.
- The wrist camera's frames are only 320 x 240. On the real arm it does see a board held in the jaws, at the bottom of the frame, but that is too coarse to judge a joint. The overhead camera is flat 2D, so it can't judge height.
- Every move goes through the model, so each step takes a few seconds. That's too slow for live tracking.
- A real arm can hurt someone. Check clearance, watch the first motions and keep the power cutoff within reach.
