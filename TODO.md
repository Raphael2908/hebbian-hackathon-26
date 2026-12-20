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
| The `hold` lane's flow on the real arm | Never run. The real arm has answered, without moving, that it can reach every pose of the flow from the hold spot the code now picks | `projectx/hold/README.md`, "What the real arm showed" |
| Gripping a real component | Never done by our code. The arm was already holding a board when we first connected, and we dropped it | |
| Voice | The `voice` lane turns speech into text with OpenAI's `gpt-transcribe`, and `python -m projectx.hold --voice` drives the arm with it. Proven with a recording and the simulator. Not yet tried with a person speaking, or on the real arm | `VOICE_FILE=fixtures/voice-commands.m4a uv run python -m projectx.hold --voice`, with `./scripts/sim.sh bench` running |
| Gripper camera | Streams as `host4_arm5_wrist`. A frame is only 320 x 240. It does see a board held in the jaws, at the bottom of the frame | `uv run rua camera snapshot host4_arm5_wrist --out FILE.jpg` |
| Bench camera | Raphael's iPhone, read through the laptop as `laptop:iPhone Camera`. It works, but it has no stand yet, so it doesn't show the bench | `uv run python -m projectx.camera` lists what macOS sees |
| OpenAI key | In `.env` on Raphael's laptop since about 1:10 PM | `uv run scripts/check_env.py` |
| The `app` lane | Spoken phrases go to the hold commands, and problems show on a page in the browser as one GPT sentence. Only its start-up failure has been run | `projectx/app/README.md` |
| The `checks` lane | Nothing. No folder | |

## To do, in order

### A. Raphael, before any code

- [x] Put `OPENAI_API_KEY` in `.env` with an editor. Never paste it into a chat.
- [x] Plug the bench camera into the laptop, or use an iPhone that the Mac lists as a camera. Done at 1:20 PM with Raphael's iPhone: it gave a sharp 1280 x 720 frame.
- [ ] **Put the iPhone on a stand, back camera facing the bench.** Lying on its back it gives black frames, and lying on its screen it shows the ceiling.
- [x] Set both cameras in `.env`. Raphael's laptop has `CAMERA_WRIST=host4_arm5_wrist` and `CAMERA_OVERHEAD=laptop:iPhone Camera` since 1:20 PM. For a simulator run, give the simulator's names on the command line: `CAMERA_OVERHEAD=sim_overview CAMERA_WRIST=sim_wrist uv run ...`. They win over `.env`.
- [x] Run `./scripts/real_arm.sh uv run scripts/check_env.py`. It said "Ready" at 1:21 PM. Run it again before the full test: it now fails when the bench camera's picture is blank.

### B. Grip a component on the real arm (the `hold` lane, needs no key)

The code is ready as far as it can be without moving the real arm. Changed on 20 Dec at 1:36 PM.

- [x] **Change where the arm holds.** The old spot came from the simulator. On the real arm it left no way to go lower or to put the board down. `find_spot()` now asks the arm and picks the nearest spot it can also put down from: 300 mm out and 160 mm up on the real arm from its rest pose, jaws almost level.
- [x] **Check every move first.** Each pose is previewed and refused if the arm can't reach it exactly. Each step is capped at 30 degrees a second.
- [x] **The limits.** A step that the arm can't reach is refused, so the fixed limits are only an outer fence.
- [x] The simulator check still passes, typed and spoken, and through the app.
- [x] **The first move ran on the real arm at 1:42 PM:** to the hold spot (300 mm out from rest) with open jaws, still for 10 s, then home. It sat 9.6 mm lower than asked.
- [x] **The full spoken test ran on the real arm at 1:46 PM, through the app:** the arm gripped Raphael's component on "Hold it" and put it down on "Put it down". At 1:55 PM it ran again with GPT reading every phrase, in any wording.
- [ ] Still untried on the real arm: "lower", "higher", "closer", "further" and a "stop" in the middle of a move.
- [ ] The arm can't move left or right, tilt or turn. Raphael asked for "move the arm to the left" during the test. GPT says on the page that it can't.
- [ ] **Ask Raphael about "release".** During the test he said "release a component onto my hand". Today every wish to let go lowers the board to the bench first, as he decided at 11:35 AM.
- [ ] Typed, with no app:  `./scripts/real_arm.sh uv run python -m projectx.hold --real-arm`. With a component between the jaws, type `hold this`, `lower`, `closer to me`, `stop`, `put it down`. Only when Raphael asks for it and is at the bench. Its first move goes from the rest pose to 300 mm out and 160 mm up.
- [ ] **Keep the bench clear under the hold spot.** The board comes down about 300 mm in front of the arm's base.
- [ ] **Read the height back after each step.** RUA says "reached" even when the arm has sagged: it sagged 11 mm on one 50 mm move.
- [ ] **Check the put-down.** `PUT_DOWN_HEIGHT_MM` is 60 mm above the bench, a simulator guess. A board held level may need another height.
- [ ] Write what happened into `projectx/hold/README.md`, under "What the real arm showed".

### C. Voice control (the `voice` lane, Raphael's)

Built on 20 Dec at 1:20 PM. `projectx/voice/README.md` has the contract, the measurements and the limits.

- [x] `projectx/voice/` listens on the laptop's microphone and sends each phrase to OpenAI's `gpt-transcribe`.
- [x] `uv run python -m projectx.voice` prints each thing it hears, with no arm.
- [x] `uv run python -m projectx.hold --voice` hands each phrase to `holder.command(text)`.
- [x] "Stop" gets through while the arm moves, and drops the commands that were waiting.
- [x] The `sounddevice` package reads the microphone. ffmpeg dropped an eighth of the sound.
- [x] Tried with Raphael speaking in the hall at 1:46 PM: the commands came out right.
- [x] Tried on the real arm, through the app, at 1:46 PM.
- [ ] The text arrives 1.2 to 1.6 s after the word ends. If that is too slow for "stop", lower `END_SECONDS` in `projectx/voice/__init__.py`.
- [x] No wake word for the hold actions: GPT reads every phrase and answers "none" for talk that isn't for the arm. Free requests to GPT still need the word "arm" first.

### D. Two cameras

- [x] Gripper camera: streaming, and `check_env.py` confirms it.
- [ ] Bench camera: once the iPhone is on its stand, `uv run python -m projectx.camera "iPhone Camera" --out fixtures/overhead-bench.jpg` saves one frame. Look at it: nobody has seen the bench through this camera yet.
- [ ] Save one frame from each camera with a component in the jaws into `fixtures/`, so the `checks` lane has real images to work on.
- [ ] **Ask Raphael what "two cameras" must show in the full test.** Today the `agent` lane passes both to GPT, and the app's page shows one picture next to each warning.

### E. Join it up (the `app` lane)

Built on 20 Dec at 1:17 PM by Raphael's other Claude session. `projectx/app/README.md` says what it does. **Only its start-up failure has been run. It has not run on the simulator or the real arm.**

- [x] The app opens the arm, makes a `Holder` on the same connection and presents the jaws.
- [x] Each spoken phrase goes to `holder.command(text)` first. "Stop" skips the queue.
- [x] A phrase that isn't a hold command reaches GPT only if it starts with "arm" and the jaws are empty. Everything else is ignored, so talk in the hall moves nothing.
- [x] A `Problem` becomes one GPT sentence on the engineer's page, http://127.0.0.1:8765/, with a camera picture.
- [ ] **Run it on the simulator first:** `./scripts/sim.sh bench` in one terminal, then `CAMERA_OVERHEAD=sim_overview CAMERA_WRIST=sim_wrist VOICE_FILE=fixtures/voice-commands.m4a uv run python -m projectx.app`.
- [x] The full test ran on the real arm at 1:46 PM and 1:55 PM: `./scripts/real_arm.sh uv run python -m projectx.app --real-arm`.
- [x] Speech is general since 1:55 PM: GPT (`gpt-6.3-astra`, Raphael's choice) reads every phrase and picks one of the arm's actions. It takes about 4 s from the end of a sentence to the arm moving. `INTENT_MODEL=gpt-4.1-mini` was faster and more often right in a 13-phrase trial.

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
