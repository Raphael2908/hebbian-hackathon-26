# To do: the full test

Handover first written on 20 Dec at 12:05 PM by Raphael's Claude Code session. Brought up to date at 4:27 PM, when Raphael had called testing done (4:20 PM). The code freeze is at 4:30 PM: Raphael moved it from 3:30 PM at 3:31 PM. Read `AGENTS.md` first for the rules, then this file, then `use-case-20-dec-26.md` for the use case and Raphael's decisions.

Keep this file current: tick an item off or rewrite it in the same sync as the work.

## The full test

One run on the real arm, with Raphael at the bench:

1. **Voice control.** Raphael speaks every command. Nothing is typed.
2. **Two cameras.** The camera on the gripper and a second camera that looks at the bench are both live.
3. **Gripping a component.** Raphael hands the arm a real component. The arm grips it, holds it, moves it on "closer to me" and "lower", freezes on "stop" and puts it down on "release" or "put it down".

"Check for me" (the joint check) and the tidy-up wow factor come after this test.

## Where things stand

Updated at 4:20 PM. The code froze at 4:30 PM (last code change 4:24 PM). **The final real-arm run, 4:28 to 4:50 PM:** 22 minutes with no fault or drop-out, 22 GPT scripts, "stop" froze the arm five times and "reset" worked four times. Written up in `projectx/app/README.md`. Everything below has run on the real arm since 2:40 PM unless it says otherwise.

| Piece | State on 20 Dec, 4:20 PM | Proof |
| --- | --- | --- |
| Reaching the real arm | Works, through RUA Cloud. This laptop's `rua` command is signed in | `./scripts/real_arm.sh uv run scripts/check_env.py` passes every arm check |
| Jaws on the real arm | Open and close | `--jaws-only --real-arm`, 11:54 AM |
| Moving the real arm | Works. About 1 mm of error on a small move, and it sits about 10 mm low at the hold spot. It moves with a component held: at 2:25 PM it held a screwdriver and moved it on "move it to the left" and "pass me the screwdriver". It fell at 3:02 PM (see Traps) and has stayed up since 3:22 PM. From 3:26 to 3:32 PM it did hold, "pass me the screwdriver" (jaws open in place), closer 40 mm, the fist bump three times and the easter egg twice | `projectx/hold/README.md`; `projectx/app/README.md`, "After the fall" |
| Gripping a real component | Works. 1:46 PM: Raphael's component, on "Hold it". 2:23 PM: "Pick up the marker" picked the marker off the bench and lifted it. "Grab the screwdriver" went to the spot and closed on nothing: the screwdriver lay across the jaws | Real-arm runs, 1:46 PM to 2:25 PM |
| Voice | Raphael speaks, `gpt-transcribe` writes it down, and GPT (`gpt-6.3-astra`) works out what he means in any words | Real-arm runs since 1:46 PM |
| Fixed moves | grip, put down, let go, closer, further, lower, higher, left, right. Since 2:39 PM GPT picks the distance in mm (about 10 for a touch, 40 for a plain move, 100 or more for out of the way, 250 at most) and the arm does it as one move, not 10 mm steps. Where the jaws may go: 100 to 370 mm out, 320 mm either side, 10 to 320 mm up, and since 3:05 PM never more than 330 mm from the shoulder (`MOST_STRETCH_MM`), about 365 mm out at hold height. A target outside is moved to the nearest point inside (`inside()`), not refused. Every pose is still asked of the arm first, at 30 degrees a second. The real arm dropped at 3:02 PM and 3:44 PM: the Raspberry Pi, not the stretch, see Traps Since 3:55 PM moves run at 40 degrees a second with something in the jaws and 60 empty (were 30), whole known phrases such as "hold this" and "lower" act with no GPT call (`QUICK_PHRASES=0` turns that off), every GPT call uses low effort (`GPT_EFFORT`), and a script is drafted while GPT still reads the phrase (`DRAFT_EARLY=0` turns that off). Since 4:17 PM "reset" or "go home" takes the arm back to the hold spot with no GPT call, keeping what it holds: it worked four times on the real arm in the final run, in 1.4 to 1.7 s | `projectx/hold/README.md` |
| Anything else | Since 2:22 PM GPT writes the whole move as a short script in one reply: open, close, `go(x, y, z)`, put down, say, and from about 2:35 PM roll, tilt and swing. `App.script` runs it through the `hold` lane, so every pose is still checked first. Since 2:37 PM GPT acts on plain requests and refuses only when the thing isn't in the picture or the lines can't do it, and a script may `open()` the jaws where they are. `roll()` ran on the real arm at 2:41 PM ("Rotate the component": the wrist went from -78 to +12 degrees with the component held). Tilt and swing haven't run yet | `projectx/app/README.md` |
| Top-down camera | Raphael's iPhone on a stand, read through the laptop as `laptop:iPhone Camera`, 1280 x 720. No fixed picture-to-mm scale: the stand got nudged at about 2:30 PM and a pick-up missed by 60 mm, so GPT measures from the jaws in each picture, as the 2:23 PM marker pick-up did Since 4:15 PM GPT, and the page, get the picture with a grid in the arm's own mm drawn on it (`projectx/camera/grid.py`), set by `BENCH_MARKS` in `.env` from two white stickers on the mat, measured with the real arm at 4:09 PM (x 303, y -111 and x 335, y 288). Move the phone and the stickers must be measured again | `uv run python -m projectx.camera` lists what macOS sees |
| Gripper camera | Streams as `host4_arm5_wrist`, 320 x 240. Off the page and out of GPT's call for each phrase since 2:13 PM, to save time. Since 3:33 PM the app starts without it when the top-down camera is on the laptop | `uv run rua camera list` |
| The engineer's page | http://127.0.0.1:8765/: the mic, the top-down picture, GPT's warnings and joint checks | `projectx/app/README.md` |
| Joint check | Built: the `checks` lane, and `projectx/app/joint_check.py`, which crops the top-down frame to the held board first. "I'm done" lifts the board towards the camera and checks it. "I'm done" (`App.inspect`) ran on the real arm at 2:43 PM: it lifted the board to 220 mm and the check said UNCLEAR, the solder side isn't facing the camera. Since then the arm turns the board over itself and looks again (not run yet). The test is written up in `projectx/app/README.md`, "The real-arm test, 2:33 to 2:44 PM". The check alone was tried on frames where the joints don't show: it said UNCLEAR, as it should. Since 2:50 PM `SOLDER_LOCAL=1` sends the check to Bowen's local detector instead (`projectx/inspection/`), with GPT as the fallback | `uv run python -m projectx.checks PHOTO.jpg` |
| Easter egg | "Jarvis, jerk it a little" bobs the jaws about 100 mm up and down 7 times, in about 33 s. It also hears "jog it a little" and "jokey a little", as the speech model wrote it. Ran through the app on the simulator at 2:56 PM, and on the real arm twice between 3:26 and 3:32 PM, once with a "stop" in the middle | `projectx/app/easter.py` |
| Gestures | Since 2:58 PM GPT's script can do a fist bump (`fist()`, 60 mm towards the engineer and back, "Fist my bump!"), a high five, a wave, a nod, a shake of the head and a little dance. Gentler, and with no fist, while the jaws hold something. All of them ran through the app on the simulator at 3:10 PM, and "fully extend the arm" stopped inside the 330 mm limit (x 324 at 279 mm up). The fist bump ran three times on the real arm between 3:26 and 3:32 PM, as a GPT script. Since 3:33 PM the fist bump and the high five are fixed moves with no GPT call, for speed: `Holder.bump()` runs one job, closing the jaws on the way out and opening them on the way back (simulator: high five 2.0 s, fist bump 7.6 s). That version is live on the real arm but not yet seen there | `projectx/app/__main__.py`, `PLAN` |
| Tidy-up (the wow factor) | Not built | |

## Raphael's decisions on 20 Dec

| When | Decision |
| --- | --- |
| 11:35 AM | The arm holds the component, not the iron. A step is 10 mm. "Stop" is the stop word. Errors go to the screen through GPT. See `use-case-20-dec-26.md` |
| 1:48 PM | Speech is general: GPT works out what the engineer means, in any words |
| 1:52 PM | The model is `gpt-6.3-astra`. A 2:15 PM trial: 25 of 25 phrases right, about 2.8 s each. `gpt-4.1-mini` was about 1 s faster but read "put it down" as "lower 3" once it saw camera pictures |
| 2:13 PM | The gripper camera's view comes off the page and out of GPT's call for each phrase, to save time |
| 2:14 PM | GPT writes a whole move in one reply, not one step per turn, to save time |
| 2:27 PM | "Let go" opens the jaws where they are. "Put it down" lowers the board to the bench first |
| 2:30 PM | "I'm done" starts the joint check |
| 2:31 PM | GPT may rotate the arm |
| 2:37 PM | "Why is GPT rejecting simple safe requests": GPT acts on plain requests and refuses only when the thing isn't in the picture or its lines can't do it. A script may open the jaws where they are |
| 2:39 PM | "Too many guard rails, it keeps moving in steps, let it decide how much to move": GPT picks each move's distance in mm, up to 250, and the arm does it as one move. The fixed limits are only an outer fence |
| 2:58 PM | "I want the arm to be fun too": GPT may do a fist bump, a high five, a wave, a nod, a shake of the head or a dance |
| 3:30 PM | "I want it to be faster": the fist bump and the high five become fixed moves, with no GPT call |
| 3:31 PM | "Extend the freeze time to 4.30pm" |
| 3:50 PM | "The positioning is tough because we only have a 2d image, is there a reference object that we can provide to help? we have a ruler": a mm grid drawn on the picture from two marks on the bench |
| 3:54 PM | "The pi is the issue. do not touch the arm. we verified with the organiser." Raphael started the real arm again at about 4:01 PM |
| 3:55 PM | "Keep improving on the speed": faster moves, no GPT call for known phrases, low effort on every GPT call |
| 2:53 PM | "Now I am in front of the claw": the engineer faces the arm from in front of the jaws. "Closer" is +x, their left is -y |

**Which way is "closer", confirmed by Raphael at 2:53 PM** ("now I am in front of the claw"): the engineer stands in front of the jaws, facing the arm. So "closer to me" is away from the base (+x), the engineer's left is the arm's right (-y), and their right is +y. `STEPS` and `SIDEWAYS` in `projectx/hold/` and one sentence in `PLAN` follow this since 2:55 PM.

## To do, in order

### A. Raphael, before any code

- [x] Put `OPENAI_API_KEY` in `.env` with an editor. Never paste it into a chat.
- [x] Plug in the top-down camera: Raphael's iPhone, since 1:20 PM.
- [x] Put the iPhone on a stand, back camera facing the bench. Done by 2:23 PM.
- [x] Set both cameras in `.env`: `CAMERA_WRIST=host4_arm5_wrist` and `CAMERA_OVERHEAD=laptop:iPhone Camera`. For a simulator run, give the simulator's names on the command line: `CAMERA_OVERHEAD=sim_overview CAMERA_WRIST=sim_wrist uv run ...`. They win over `.env`.
- [ ] Before the demo, run `./scripts/real_arm.sh uv run scripts/check_env.py`. It fails when the top-down picture is blank.

### B. Grip a component on the real arm (the `hold` lane)

- [x] The hold spot comes from the arm: `find_spot()` picks the nearest spot it can also put down from, 300 mm out and 160 mm up from rest, jaws almost level.
- [x] Every pose is previewed and refused if the arm can't reach it exactly. Every move is capped at 30 degrees a second.
- [x] The full spoken test ran on the real arm at 1:46 PM and 1:55 PM: grip on "Hold it", put down on "Put it down".
- [x] Left and right, since 2:22 PM. Raphael asked for "move the arm to the left" at 2:11 PM, and the app refused it then because GPT didn't move a held board.
- [x] After a GPT run, the arm reads back its real jaw angle as well as its position. "Put the board down" failed twice at 2:12 PM because it kept the old angle, which the sagged arm couldn't reach.
- [x] "Release": "let go" opens the jaws where they are, "put it down" lowers first. Raphael's decision, 2:27 PM.
- [x] GPT picks the distance and the arm makes one move, since 2:39 PM. A target past the fence or the stretch limit goes to the nearest point inside it.
- [x] The whole demo ran through the app on the simulator at 2:53 PM and 2:59 PM, typed. Three bugs it found are fixed (3:03 PM): moves after a tilt near the top, the way back after "put it down" and after "I'm done".
- [ ] Left as it is: Ctrl+C while the jaws grip says "Take the board: the arm is going home" and goes home at once, with the board still in the jaws. Take the board before you quit.
- [x] `roll()` and "I'm done" ran on the real arm at 2:41 PM and 2:43 PM.
- [ ] Not run on the real arm yet: tilt and swing, and the board turning itself over when the check can't see the solder side (`holder.flip()`).
- [ ] Not recorded on the real arm yet: a "stop" in the middle of a move.
- [ ] **Keep the bench clear under the hold spot.** The board comes down about 300 mm in front of the arm's base.
- [ ] **Read the height back after each step.** RUA says "reached" even when the arm has sagged: it sagged 11 mm on one 50 mm move.

### C. Voice control (the `voice` lane)

- [x] `projectx/voice/` sends each phrase from the laptop's microphone to OpenAI's `gpt-transcribe`. It works with Raphael speaking in the hall.
- [x] "Stop" gets through while the arm moves, and drops the commands that were waiting. Its text arrives 1.2 to 1.6 s after the word ends. Lower `END_SECONDS` in `projectx/voice/__init__.py` if that's too slow.
- [x] GPT reads every phrase and answers "none" for talk that isn't for the arm.

### D. Two cameras

- [x] Both cameras stream. The gripper camera's view is no longer on the page or in GPT's call for each phrase (2:13 PM).
- [ ] Save one top-down frame with a component in the jaws into `fixtures/`, but only if it shows no people: the repo goes public.

### E. Join it up (the `app` lane)

- [x] Ran on the simulator at 1:25 PM and 1:28 PM with `fixtures/voice-commands.m4a`, and on the real arm from 1:46 PM.
- [x] Speech is general: GPT reads every phrase and picks a fixed move, a script, the joint check or nothing.
- [x] A `Problem` becomes one GPT sentence on the page.
- [x] The full test: `./scripts/real_arm.sh uv run python -m projectx.app --real-arm`.

### F. After the full test

- [x] The `checks` lane, built by Raphael's other Claude session at 2:03 PM. GPT reports gaps, bridges and too much solder, and the code sets the verdict: a gap or a bridge fails, too much solder warns, joints it can't see are UNCLEAR. It works on any photo.
- [x] "I'm done" and "check for me": `App.inspect()` lifts the held board over the hold spot towards the camera, waits 1.5 s, takes the top-down frame and calls `check_now()`, which crops to the board and enlarges it. Built, not yet run on the real arm.
- [x] The check can't lose the board to a bad crop: since 3:17 PM GPT gets the zoom and the whole frame. The phone moved in the 2:50 PM station reset, so `ZOOM_CENTRE` is only a guess until it is measured again.
- [ ] Put the board under the phone for the check: set `CHECK_SPOT_MM="x,y,z"` in `.env` and "I'm done" shows the board there, with no code change (since 3:15 PM). Without it, the board goes over the hold spot, up to 320 mm.
- [ ] A real verdict from the top-down camera. At 1280 px across the bench a board is about 70 px wide, and even at 1080p a 1.5 mm joint would be about 5 px, so UNCLEAR is the honest answer and the page says to hold the solder side about 10 cm under the phone. The resolution stays at 720p for the freeze, so pick-ups don't change before the demo. A phone photo close up goes through `uv run python -m projectx.checks PHOTO.jpg`.
- [ ] Bowen's local detector, on `main` since 2:50 PM (Raphael's call at 2:49 PM, though it bends the OpenAI-only rule). To use it:
  1. Get SolderCheck.zip from Bowen, unzip it to `~/Downloads/SolderCheck` and run `sh setup.sh` there. It makes its own Python 3.12 and holds the model and photos, which stay out of Git.
  2. `uv run python -m projectx.inspection --verify` checks it on the saved photos.
  3. Start the app with `SOLDER_LOCAL=1` in front. "I'm done" then hands 2 or 3 top-down frames to the detector, which opens its own viewer window and puts its verdict on the page. If it is missing or fails, the GPT check runs instead.
  4. `projectx/app/__main__.py` line 413 must pass `picture=self.picture` to `check_now()`, so the detector gets more than one frame. Until then it falls back to GPT every time.
- [ ] The wow factor: the arm tidies the workstation. Not built.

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
| Run the demo on the real arm | `./scripts/real_arm.sh uv run python -m projectx.app --real-arm` |
| Check solder joints in a photo, with no arm | `uv run python -m projectx.checks PHOTO.jpg` |
| Sign in again if the cloud says to | `uv run rua auth login` |

## Traps we already fell into

- **The Raspberry Pi drops the arm's controller, and the arm falls.** At 3:02 PM, after "Fully extend the arm" (GPT wrote `go(450, 0, 160)` while the fence allowed 460 mm), the controller dropped out on the next command ("No fresh feedback from host4-robot2-arm1 for 3.0 seconds"), the arm faulted, lost torque and fell to the bench, stretched out. We first blamed the stretch and limited it to 330 mm from the shoulder (`MOST_STRETCH_MM`). Then it dropped out again at 3:44:56 PM at a modest pose (317 mm out, 197 mm up). Both of the real arm's drop-outs on 20 Dec (3:02 PM, at 450 mm out, and 3:44:56 PM, at a modest 317 mm out and 197 mm up) end in RUA's session list with the reason "controller_offline". The controller's own traces (`rua debug traces`) show no motor over 47% load, 11.8 to 12.0 V and 33 to 38 C in the minutes before each. So the cause is the Raspberry Pi that runs the arm's controller, not the arm straining: the organiser confirmed it at about 3:54 PM, and Raphael said not to touch the arm until he says so. **Don't send anything to the real arm until Raphael says so.** The stretch limit stays: it does no harm.
- **A start can fail in our code, not the hardware.** At 3:09 and 3:23 PM the real arm started folded with its jaws up. RUA's solver kept them up at the hold spot and answered "not within tolerance" for poses it reached to under 1 mm, so `find_spot()` found nothing. Fixed at 3:25 PM: `find_spot()` tries jaw angles of its own, and `fits()` accepts 2 mm and 1 degree (`projectx/hold/__init__.py`).
- **A plain `uv run rua ...` reaches the real arm** while this laptop is signed in to RUA Cloud. Python code reaches the simulator unless it runs through `./scripts/real_arm.sh`. So the two can point at different arms. `rua state` and `rua camera ...` only read. Never run `rua enable`, `rua job` or `rua connect` to try something out.
- **Sign out to use the simulator through the `rua` command:** `uv run rua auth logout`. Python code doesn't need that.
- **Move the real arm only when Raphael asks for that motion in your own session**, with him at the bench. An earlier yes doesn't carry over. One agent drives at a time: another Claude session may still be open on this laptop.
- **`rua auth token` needs `--api-url`**, and its token lasts under an hour. `scripts/real_arm.sh` fetches a fresh one for each command. A single run longer than an hour has not been tried.
- **The simulator is not the real arm.** They differ in the rest pose, the sag and the jaw angles the arm can reach. Try a move on the simulator, then check it with `preview_pose` on the real arm before it moves.
- **`uv run ruff format projectx` also reformats the code blocks in the lane READMEs.** Format only the files you changed. `scripts/sync.sh` already does.
- **With two agents in one folder, sync only your own files:** `./scripts/sync.sh "what changed" PATH...`.
- **The iPhone's first frame after the camera opens is black.** Throw it away. `check_env.py` fails on a blank picture.
- **The iPhone can stop giving video.** At 2:16 PM it gave none for about 3 minutes, and ffmpeg said "Selected pixel format (yuv420p) is not supported by the input device". It came back by itself.
- **A fixed picture-to-mm scale breaks when the phone moves.** The stand got nudged at about 2:30 PM and a pick-up missed by 60 mm. GPT now measures from the jaws in each picture. `ZOOM_CENTRE` in `projectx/app/joint_check.py` (measured at 2:35 PM) still assumes the phone stays put: if the joint-check zoom misses the board, measure it again.
- **A pause in the middle of a sentence splits it into two commands.** In the 4:15 to 4:20 PM real-arm test, "Rotate the component." and "180 degrees." arrived as two phrases and the arm rolled 270 degrees in all. Say a request in one breath, or raise `VOICE_END_SECONDS` in `.env` (the pause that ends a phrase, 0.4 s by default). Write-up in `projectx/app/README.md`.
- **The speech model can mishear.** It wrote "head" for "hand" twice: "move it to where my head is".
- **One simulator at a time.** Two agents on `127.0.0.1:8792` knock each other's jobs out with "arm is busy". Ask before you use one someone else started.
- **If `$kt` in Codex loads something unrelated,** a personal skill with the same name is hiding the repo's copy. Read this file and `AGENTS.md` directly.

## Who owns what

Raphael owns all six lanes: `agent`, `app`, `camera`, `checks`, `hold` and `voice`. An agent working for Raphael may change them, but only one agent edits a file at a time: ask first in `projectx/app/__main__.py` and `projectx/hold/`, which change every few minutes during the real-arm tests.
