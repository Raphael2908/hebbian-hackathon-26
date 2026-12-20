# hold

Owner: Raphael2908 (Raphael)

The arm is the engineer's third hand: it holds a board while the engineer solders it, and moves it a little when asked. `use-case-20-dec-26.md` has the whole use case. This lane carries out the fixed commands directly, with no GPT and no cameras, so it needs no OpenAI key and a step takes about half a second.

## What other lanes may call

```python
from projectx.hold import Holder, hold_session

async with hold_session() as holder:  # its own connection to the arm
    await holder.present()  # move to the hold spot with open jaws
    line = await holder.act("lower", 2)  # an action GPT picked: see ACTIONS
    point = await holder.go([324, 103, 70])  # to a point in mm, at a jaw angle the arm can hold
    held = await holder.grip()  # close the jaws: True if they stopped on something
    await holder.open_jaws()  # open them where they are
    line = await holder.command("lower, lower")  # or one of the few phrases the arm knows itself
    await holder.stop()  # freeze the arm at once, from any task

holder = Holder(bench.client, bench.arm_name)  # on a connection the agent lane already has
holder.position = None  # after anything else moved the arm: the next step reads the pose afresh
```

The `app` lane relies on `holder.position = None` and on `holder.gripping`. Keep both when you change `Holder`.

`act(action, times)` does one of `ACTIONS` (`grip`, `release`, `put_down`, `closer`, `further`, `left`, `right`, `lower`, `higher`) and returns one line for the screen. The app uses it: GPT works out what the engineer means, in any words, and picks the action. `command(text)` is the same with no GPT, for typing and for when GPT can't be reached: it knows only the phrases in the table below. `command(text)` takes the engineer's words and returns one line for the screen. It returns `None` when the words aren't one of its commands, so the caller can pass them on to GPT. When the arm can't do it, it raises `Problem`, the agent lane's, with the reason.

| The engineer says | The arm |
| --- | --- |
| "hold this", "hold it" | Closes the jaws. If they close on nothing, it opens them again and raises `Problem` |
| "closer to me", "further" | Moves away from its base, or towards it. The engineer stands in front of the jaws and faces the arm (Raphael, 2:53 PM, after the station was reset). Until then they stood behind the base and these went the other way. `act(action, times)` moves `times` x 10 mm as one move |
| "left", "right" (through `act()` only) | Moves to the engineer's left, which is the arm's right (-y), or to their right |
| "let go", "release" | Opens the jaws where they are. Raphael's decision at 2:27 PM: the engineer has hold of the thing |
| "lower", "higher" | Moves down or up |
| "lower, lower, lower" | A word said several times is that many steps |
| "release", "put it down" | Lowers the board to 60 mm above the bench in stages, opens the jaws, and goes back to the hold spot |
| "stop", anywhere in the words | Freezes at once and keeps its grip. A command that was running ends with `Problem` |

- **Limits.** The jaws stay within 330 mm of the shoulder (`MOST_STRETCH_MM`, about 365 mm out at hold height), and inside a fence of 100 to 370 mm forward, 320 mm to either side and 10 to 320 mm up. A point past that becomes the nearest point inside (`inside()`), so a long move stops at the edge and says how far it went. Reachable is not the same as able to hold: on 20 Dec at 3:02 PM the real arm went to 450 mm out, which RUA called reachable, and lost its controller there. 365 mm is the furthest it has held a component.
- **Turns.** `turn("roll" | "tilt" | "swing", degrees)` moves one joint: the wrist's roll (180 at most), the wrist's pitch (45, positive tips the jaws up) or the base (90, positive to the arm's left). A turn past a joint's limit goes as far as the limit allows. `flip()` turns what the jaws hold upside down and gives the degrees to turn back by. Each turn sends the joints as the arm measures them, so the arm settles a millimetre or two lower each time (simulator, 2:52 PM).
- **Checked on the bench simulator, 2:51 PM:** swing +30 moved the jaws 79 mm to the arm's left, tilt +45 tipped them up, a roll and a flip of 180 and back, moves of up to 160 mm as one move, and the lift to 220 mm, flip, flip back and return that "I'm done" does. On the real arm only `roll(90)` has run.
- **To stop a move, call `stop()` or `command("stop")` from another task** while the first `command()` is still running. `__main__.py` shows how.
- `holder.gripping` says whether the jaws hold something now.
- `hold_session()` enables the arm. On the way out it sends the arm home and powers it off, like the agent lane's `connect()`. A real arm needs `real_arm=True`.
- The numbers are constants at the top of `__init__.py`: `HOLD_HEIGHT_MM`, `HOLD_REACH_MM`, `STEP_MM`, the two limits, `PUT_DOWN_HEIGHT_MM` and `SPEED`.

## Run it alone

```bash
./scripts/sim.sh bench                       # in its own terminal: the simulator with a part
uv run python -m projectx.hold --sim-part    # a stand-in hand gives the part, and every command is checked
uv run python -m projectx.hold               # you type what the engineer would say
uv run python -m projectx.hold --voice       # you say it. Needs OPENAI_API_KEY and a microphone
uv run python -m projectx.hold --real-arm    # the same on the real arm. Someone must watch it
uv run python -m projectx.hold --jaws-only   # only open and close the jaws, then go home. The first thing to try on a real arm, with --real-arm
```

`--sim-part` grips the part, measures the hold, steps it down and closer, stops in the middle of a put-down and then puts the part down. It prints `PASS` or `FAIL`. On 20 Dec it passed:

| Check | Result |
| --- | --- |
| Held still for 10 s | Moved 0.01 mm |
| Pushed with 1 N | Moved under 1.5 mm |
| "lower, lower, lower" then "closer to me" | The part moved 30.7 mm down and 8.8 mm closer |
| One step | About 0.5 s |
| "stop" in the middle of "put it down" | The arm froze with the part still in its jaws |
| "put it down" | The part ended on the bench with the jaws open |

## What the real arm showed

First runs on the real arm, 20 Dec, through RUA Cloud with `./scripts/real_arm.sh`. Raphael asked for each one from the bench.

| When | What | Result |
| --- | --- | --- |
| 11:54 AM | `--jaws-only --real-arm`: open, close and open the jaws | Worked. The board that was in the jaws dropped, as agreed, and the jaws then closed all the way. 23 s in all |
| 11:57 AM | A 10 mm move to the arm's left (world +Y) at 20 degrees a second, with what is now `scripts/nudge_sideways.py` | Worked. RUA reported the pose reached. The arm measured 9.1 mm, so it stopped 0.9 mm short |
| 11:59 AM | 50 mm to the left in a straight line, then back, with the same script and `--back` | Worked both ways. Out, it measured 48.5 mm sideways but also sagged 11.2 mm lower. Back, it ended 1.7 mm to the side of the start and 1.3 mm low |
| 1:33 PM | Asked the arm about the hold flow's poses. Nothing moved | With the old hold spot (200 mm out, 200 mm up) the arm could not go lower at all, and could not reach the put-down height. The changed code picks 280 mm out and 160 mm up with the jaws almost level. From there the arm says it can do 10 steps lower, 4 higher, 4 closer, 4 further, and the whole put-down |
| 1:42 PM | The flow's first move, `present()`: from rest to the hold spot with open jaws, 10 s there, then home | Worked, in 4.8 s. From its rest pose the arm picked 300 mm out, not 280. It measured 298.7 mm out and 150.4 mm up, so 9.6 mm lower than asked, and it stayed there without moving for the 10 s |
| 1:46 PM | The full spoken test through the app: Raphael at the bench with a real component | Worked. "Hold this" and "Hold it" gripped the component, and "Put it down" lowered it to the bench and opened the jaws. The fixed phrases were the problem: "grab it", "close the gripper" and "let go" did nothing |
| 1:55 PM | The same with GPT reading every phrase | Worked. "Okay, hold" gripped, "Release it" put the board down, and "Can you grab the screwdriver?" got a GPT reply on the page that the arm can't |
| 2:12 PM | "Put the board down", after a failed GPT run had made the lane read the arm's position back | Refused twice: "the arm can't lower the board to the bench from here". The arm had sagged 2 mm off the centre line, and from there it can't hold the jaw angle it was sent to. Fixed: reading the position back now takes the arm's real jaw angle too |
| 2:23 PM | GPT's script for "pick up the marker": `go()` to x 324, y 103, down to 15 mm, close, up | Worked. The jaws stopped on the marker at an opening of 0.25 and lifted it |
| 2:24 PM | "Closer to me" at y 101, and again at y 80 with a screwdriver held | Refused: off the centre line the arm can't keep one jaw angle. Fixed at 2:27 PM: a step that can't keep the angle takes the angle the arm can hold at the new spot |
| 2:26 PM | "Put it down" at y -100, after a pick-up at 15 mm | Worked: straight down, jaws open, back to the hold spot |
| 2:34 PM | "Let go" with a component held | The jaws opened where they were (`open_jaws()`) |
| 2:41 PM | 120 mm to the right in one move, then 100 mm up asked from 160 mm | Worked. The move up went 60 mm and stopped at the 220 mm fence |
| 2:41 PM | `turn("roll", 90)` with a component held: a joints goal in `run_job` | Worked. The wrist's roll read -78 before and +12 after |
| 2:42 PM | "Put it down" after that turn | Worked: the lane read the jaw angle back from the arm, lowered, let go and went back to the hold spot |
| 2:43 PM | `go()` over the hold spot as high as the arm reaches, for the check | Reached 220 mm with a board held, and came back |
| 2:55 PM | "Move the arm towards me", "up", with a component held, the engineer now in front of the jaws | Worked: out to 360 mm and up to 220 mm, each as one move |
| 3:02 PM | "Fully extend the arm": `go(450, 0, 160)`, inside a fence widened to 460 mm six minutes before | **The arm faulted and fell.** It reached 450 mm. On the next command its controller dropped out ("No fresh feedback from host4-robot2-arm1 for 3.0 seconds"), the arm lost torque and came down on the bench, stretched out. RUA had called the point reachable |
| 3:05 to 3:12 PM | Getting the arm back after the fall | Not back yet. Twice it answered again while powered down (3:05 and 3:08 PM, the second time with fresh readings and its camera). Each time it dropped out again: at 3:09 PM the app connected and switched it on, every pose check came back unreachable, and switching it off was refused with "The control loop is not running". `rua clear-fault` was refused the same way. It looks like hardware (motor power or a motor), which we can't confirm from the laptop |
| 3:22 to 3:28 PM | The arm stayed up from 3:22 PM. Started at 3:26 PM after the hold-spot fix | Worked: hold spot 280 mm out with the jaws 6 degrees below level, a grip, 40 mm closer, out to 360 mm and back with the jaws closed (the fist bump), and a stop in the middle of a bob |
| 3:33 to 3:40 PM | `bump()`, the fist bump and high five as one job, and the stretch limit with a marker held | Worked: high five 3.3 s, fist bump 11.2 s (the jaws are 7.5 s of it, so they now close to `FIST` = 0.4 only), 360 mm out and held, a roll of 90 degrees and back, a screwdriver lowered into a cup and let go |

- **Expect about 1 mm of error on a small move.** After the 10 mm move the arm went home and ended 1.3 mm from where it started. The error adds up: after three runs it rested 3 mm from where it began.
- **At the hold spot the arm sits about 10 mm low.** Steps are 10 mm from where it was sent, so they stay even, but every height is about 10 mm under the number. The put-down lets go at about 50 mm, not 60.
- **The hold spot depends on how the arm stands when it starts.** From rest it is 300 mm out. From another pose it was 280.
- **Someone else can hold the arm.** At 1:41 PM a session on another computer was running a job, and ours was refused with "An arm is reserved by a running job". Nothing moved. Wait and try again.
- **The arm sags when it reaches further out.** The 50 mm move stretched the arm by about 6 mm of reach and it dropped 11 mm in height. RUA still reported the pose as reached. So a "reached" from RUA doesn't mean the height is right: read the measured position back, or check with a camera.
- **The real arm keeps its jaws almost level, and the simulator tilts them 60 degrees down.** So the two can't hold at the same spot. With level jaws the arm reaches low heights only 280 to 300 mm out. `find_spot()` asks the arm and picks the spot, and every move is checked with the arm first and refused if it can't reach it exactly.
- **Every move is capped** at 40 degrees a second with something in the jaws (`SPEED`) and 60 with the jaws empty (`FREE_SPEED`). RUA's own top is 143. It was 30 for everything until 3:55 PM on 20 Dec: the new speeds have run on the simulator only, so watch the first real moves.
- **The real arm's rest pose is not the simulator's.** It rests with the jaws level and pointing forward, 251 mm in front of the base and 155 mm up, and the jaws close left to right. That may be a better hold pose than `HOLD_SPOT_MM`, which nobody has tried on the real arm yet.
- **A move to the side is a turn about the base.** The arm has 5 joints, so the jaws' direction turns with it: 2.7 degrees for 10 mm at that reach. Left (+Y) is a negative `shoulder_pan` angle on this arm.
- **Going home doesn't move the real arm far**, because it starts from its rest pose. The arm stays up when the power goes off.

## What the simulator showed

Found on 20 Dec, on the simulator only.

- **The jaws can't be held level.** With the jaws pointing straight forward, the arm couldn't reach any spot we tried in front of it (160 to 360 mm forward, 80 to 240 mm up). At the hold spot they point about 45 degrees down and forward, and they close left to right.
- **A move needs a jaw angle.** RUA refuses a position on its own ("A pose goal requires an orientation"). `present()` asks `preview_pose` for an angle the arm can reach.
- **The point RUA steers sits against the fixed jaw, not midway between the jaws.** A 20 mm part ends up with its centre 11 mm to one side of it. Code that picks a part up has to allow for that.
- **The jaws are slow over their full travel.** Closing on nothing and opening again took about 8 s. Gripping a part that is already between them is quick.
- **With the hold spot's jaw angle, the arm reaches less than you'd think.** It can't go above 200 mm, and under 80 mm up it needs to be at least 220 mm out. The limits in `__init__.py` come from this.
- **Picking the part off the holder from above failed** in the one try: the jaws knocked it over, most likely because of that offset. That is why the engineer hands the part to the arm.
- **The simulated grip is firmer than a real one.** With MuJoCo's default settings the gripped part crept out of the jaws at about 0.25 mm a second, so `scripts/sim_bench.xml` turns on `noslip_iterations`.

## What the simulator can't tell us

Check these on the real arm before the demo. None is measured yet.

- **Heat.** The jaws are printed plastic. Grip the part well away from the joint being soldered.
- **Grip strength and wobble.** The simulator's grip and joints are stiffer than real servos. Press on a held part with a cold iron and see how far it moves.
- **Holding for minutes.** The servos warm up while they hold. Keep parts light and the hold spot close to the base.
- **The hold spot.** The arm picks it: the nearest spot 200 to 300 mm out and 160 mm up from which it can also lower the board straight down to where it lets go. That is 280 mm out on the real arm and 200 mm on the simulator. Whether that suits the engineer's hands is for a person to try.

## To do

`TODO.md` at the top of the repo has the ordered list for the full test. Against the walkthrough in `use-case-20-dec-26.md`, this lane still lacks:

- **The full flow on the real arm.** The real arm has answered that it can reach every pose of the flow (see "What the real arm showed"), but it has not moved through it. Start typed: `./scripts/real_arm.sh uv run python -m projectx.hold --real-arm`.
- **"Check for me":** carry the board to a fixed spot in front of the camera and show both sides. The simulator reported jaw angles from 20 to 340 degrees as reachable, which is enough for a half turn, but nobody has tried it with a part in the jaws.
- **Spoken commands with a person and the real arm.** `--voice` works on the simulator from a recording (20 Dec, 1:15 PM). Nobody has spoken to it yet. See `projectx/voice/README.md`.
- **Errors on the app's screen.** `command()` raises `Problem` with a plain reason. The `app` lane is to have GPT turn that into a reply for the engineer.
- **A board in the simulator.** The simulated part is a 20 mm block, not a thin 4 cm board gripped by its edge.
