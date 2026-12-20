# To do: the full test

Handover written on 20 Dec at 12:05 PM by Raphael's Claude Code session, for the Codex agent that takes over. Read `AGENTS.md` first for the rules, then this file, then `use-case-20-dec-26.md` for the use case and Raphael's decisions.

Keep this file current: tick an item off or rewrite it in the same sync as the work.

## The full test

One run on the real arm, with Raphael at the bench:

1. **Voice control.** Raphael speaks every command. Nothing is typed.
2. **Two cameras.** The camera on the gripper and a second camera that looks at the bench are both live.
3. **Gripping a component.** Raphael hands the arm a real component. The arm grips it, holds it, moves it on "closer to me" and "lower", freezes on "stop" and puts it down on "release" or "put it down".

"Check for me" (the joint check) and the tidy-up wow factor come after this test.

## Where things stand

| Piece | State on 20 Dec, 12:05 PM | Proof |
| --- | --- | --- |
| Reaching the real arm | Works, through RUA Cloud. This laptop's `rua` command is signed in | `./scripts/real_arm.sh uv run scripts/check_env.py` passes every arm check |
| Jaws on the real arm | Open and close | `--jaws-only --real-arm`, 11:54 AM |
| Moving the real arm | Works for small moves. About 1 mm of error, and an 11 mm sag in height when it reached 6 mm further out | Two one-off moves, 11:57 and 11:59 AM. See `projectx/hold/README.md` |
| The `hold` lane's commands | Pass on the simulator only. Typed, not spoken | `uv run python -m projectx.hold --sim-part` prints `PASS` |
| The `hold` lane's flow on the real arm | Never run. Its first move, `present()`, has only run on the simulator | |
| Gripping a real component | Never done by our code. The arm was already holding a board when we first connected, and we dropped it | |
| Voice | The `voice` lane turns speech into text with OpenAI's `gpt-transcribe`, and `python -m projectx.hold --voice` drives the arm with it. Proven with a recording and the simulator. Not yet tried with a person speaking, or on the real arm | `VOICE_FILE=fixtures/voice-commands.m4a uv run python -m projectx.hold --voice`, with `./scripts/sim.sh bench` running |
| Gripper camera | Streams as `host4_arm5_wrist`. A frame is only 320 x 240. It does see a board held in the jaws, at the bottom of the frame | `uv run rua camera snapshot host4_arm5_wrist --out FILE.jpg` |
| Bench camera | No USB camera was plugged into the laptop at 12:02 PM. The `camera` lane has only been tried with the MacBook's built-in camera | `uv run python -m projectx.camera` lists what macOS sees |
| OpenAI key | In `.env` on Raphael's laptop since about 1:10 PM | `uv run scripts/check_env.py` |
| The `app` lane | Typed requests to GPT. Never run with a real GPT model. It doesn't know the `hold` lane yet | |
| The `checks` lane | Nothing. No folder | |

## To do, in order

### A. Raphael, before any code

- [x] Put `OPENAI_API_KEY` in `.env` with an editor. Never paste it into a chat.
- [ ] Plug the bench camera into the laptop, or use an iPhone that the Mac lists as a camera.
- [ ] Set both cameras in `.env`: `CAMERA_WRIST=host4_arm5_wrist`, and `CAMERA_OVERHEAD=laptop` for a USB camera or `CAMERA_OVERHEAD=laptop:NAME` to pick one by part of its name.
- [ ] Run `./scripts/real_arm.sh uv run scripts/check_env.py`. Every line should say ok.

### B. Grip a component on the real arm (the `hold` lane, needs no key)

Do this first. It needs nothing from section A.

- [ ] **Change where the arm holds.** `present()` moves to `HOLD_SPOT_MM`, 200 mm out and 200 mm up, with the jaws tilted 45 degrees down. That came from the simulator. The real arm rests with level jaws at 251 mm out and 155 mm up, which already looks like a good hold pose. Simplest: make `present()` keep the pose the arm rests in and only open the jaws. Read the pose and jaw angle from the arm, as `/tool/orientation` in `RobotTools.observe()` gives them, in place of asking `preview_pose` for an angle.
- [ ] **Copy the careful move from `scripts/nudge_sideways.py`.** It is the script that moved the real arm at 11:57 and 11:59 AM: it reads the pose, previews the target, moves at 20 degrees a second and reads the measured position back. It runs on the simulator too.
- [ ] **Measure the limits again for that jaw angle.** `FORWARD_LIMITS_MM` and `HEIGHT_LIMITS_MM` were measured on the simulator with the tilted jaws. One `preview_pose` call with a grid of poses does it and moves nothing.
- [ ] **Run the flow by typing:** `./scripts/real_arm.sh uv run python -m projectx.hold --real-arm`. With a component between the jaws, type `hold this`, `lower`, `closer to me`, `stop`, `put it down`. Only when Raphael asks for it and is at the bench.
- [ ] **Read the position back after each step.** RUA says "reached" even when the arm has sagged. Report the measured height, and correct for it if a step lands more than a few mm off.
- [ ] **Check the put-down.** `PUT_DOWN_HEIGHT_MM` is 60 mm above the bench, a simulator guess. A board held level may need another height.
- [ ] Write what happened into `projectx/hold/README.md`, under "What the real arm showed".

### C. Voice control (the `voice` lane, Raphael's)

Built on 20 Dec at 1:20 PM. `projectx/voice/README.md` has the contract, the measurements and the limits.

- [x] `projectx/voice/` listens on the laptop's microphone and sends each phrase to OpenAI's `gpt-transcribe`.
- [x] `uv run python -m projectx.voice` prints each thing it hears, with no arm.
- [x] `uv run python -m projectx.hold --voice` hands each phrase to `holder.command(text)`.
- [x] "Stop" gets through while the arm moves, and drops the commands that were waiting.
- [x] The `sounddevice` package reads the microphone. ffmpeg dropped an eighth of the sound.
- [ ] **Try it with Raphael speaking:** `uv run python -m projectx.voice`, then say the commands. Only a recording has been tried. If words are missed, run it with `--cut-only` to see how loud the voice is against the room.
- [ ] **Try it on the real arm, after section B:** `./scripts/real_arm.sh uv run python -m projectx.hold --voice --real-arm`.
- [ ] The text arrives 1.2 to 1.6 s after the word ends. If that is too slow for "stop", lower `END_SECONDS` in `projectx/voice/__init__.py`.
- [ ] Decide whether a wake word is needed. The microphone hears the whole hall, and in the app anything that isn't a hold command goes to GPT.

### D. Two cameras

- [ ] Gripper camera: already streaming. Confirm with `uv run rua camera list`.
- [ ] Bench camera: plug it in, then `uv run python -m projectx.camera --out fixtures/overhead-bench.jpg` saves one frame. This has never been tried with a USB camera.
- [ ] Save one frame from each camera with a component in the jaws into `fixtures/`, so the `checks` lane has real images to work on.
- [ ] **Ask Raphael what "two cameras" must show in the full test:** both pictures on the app's screen, or both only passed to GPT. Today the `agent` lane passes both to GPT and shows neither.

### E. Join it up (the `app` lane)

- [ ] In `projectx/app`, open the arm with `connect()`, make `Holder(bench.client, bench.arm_name)` on the same connection and call `await holder.present()`.
- [ ] For each piece of text from the `voice` lane: try `holder.command(text)` first. If it returns `None`, pass the text to GPT with `bench.do(text)`.
- [ ] When `holder.command()` raises `Problem`, have GPT turn the reason into a reply on the app's screen. Raphael decided this: errors go to the screen through GPT, and the arm doesn't speak.
- [ ] `connect()` needs the OpenAI key and both cameras, so section A comes first. For the arm alone, `hold_session()` needs neither.
- [ ] Run the full test: `./scripts/real_arm.sh uv run python -m projectx.app --real-arm`.

### F. After the full test

- [ ] The `checks` lane: look at a frame of the solder side and report gaps, bridges and too much solder. `use-case-20-dec-26.md` says what each looks like. It needs photos of real good and bad joints in `fixtures/` first.
- [ ] "Check for me" in the `hold` lane: carry the board to the bench camera and show both sides.
- [ ] The wow factor: the arm tidies the workstation. Nothing is decided beyond that. See `use-case-20-dec-26.md`.

## How to run things

| To | Run |
| --- | --- |
| Check everything against the real arm | `./scripts/real_arm.sh uv run scripts/check_env.py` |
| Read the real arm's state, moving nothing | `uv run rua state` |
| Open and close the real jaws only | `./scripts/real_arm.sh uv run python -m projectx.hold --jaws-only --real-arm` |
| Run the hold flow by typing, on the real arm | `./scripts/real_arm.sh uv run python -m projectx.hold --real-arm` |
| Check a small sideways move on the real arm, moving nothing | `./scripts/real_arm.sh uv run scripts/nudge_sideways.py 10 --preview-only --real-arm` |
| Print what the microphone hears, with no arm | `uv run python -m projectx.voice` |
| Say the commands to the real arm | `./scripts/real_arm.sh uv run python -m projectx.hold --voice --real-arm` |
| Start the simulator with a part to grip | `./scripts/sim.sh bench`, in its own terminal |
| Check the hold flow on the simulator | `uv run python -m projectx.hold --sim-part` |
| Sign in again if the cloud says to | `uv run rua auth login` |

## Traps we already fell into

- **A plain `uv run rua ...` reaches the real arm** while this laptop is signed in to RUA Cloud. Python code reaches the simulator unless it runs through `./scripts/real_arm.sh`. So the two can point at different arms. `rua state` and `rua camera ...` only read. Never run `rua enable`, `rua job` or `rua connect` to try something out.
- **Sign out to use the simulator through the `rua` command:** `uv run rua auth logout`. Python code doesn't need that.
- **Move the real arm only when Raphael asks for that motion in your own session**, with him at the bench. An earlier yes doesn't carry over. One agent drives at a time: another Claude session may still be open on this laptop.
- **`rua auth token` needs `--api-url`**, and its token lasts under an hour. `scripts/real_arm.sh` fetches a fresh one for each command. A single run longer than an hour has not been tried.
- **The simulator is not the real arm.** They differ in the rest pose, the sag and the jaw angles the arm can reach. Try a move on the simulator, then check it with `preview_pose` on the real arm before it moves.
- **`uv run ruff format projectx` also reformats the code blocks in the lane READMEs.** Format only the files you changed. `scripts/sync.sh` already does.
- **With two agents in one folder, sync only your own files:** `./scripts/sync.sh "what changed" PATH...`.
- **If `$kt` in Codex loads something unrelated,** a personal skill with the same name is hiding the repo's copy. Read this file and `AGENTS.md` directly.

## Who owns what

Raphael owns the five lanes that exist: `agent`, `app`, `camera`, `hold` and `voice`. An agent working for Raphael may change them. `checks` is free: the first one on `main` owns it.
