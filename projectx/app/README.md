# app

Owner: Raphael2908 (Raphael)

The demo at the bench. The engineer speaks. The arm holds the board, moves it and puts it down. When anything goes wrong, GPT tells the engineer in one sentence on a page in the browser.

## The engineer's page

The app opens one local page, http://127.0.0.1:8765/, in the browser. It shows only:

- **The mic:** a green, pulsing dot while it listens, and the last phrase it heard.
- **Both cameras, side by side:** the arm's own camera (`CAMERA_WRIST`, on the gripper) and the top-down camera (`CAMERA_OVERHEAD`; the simulator's overview on the simulator), each renewed twice a second.
- **Joint checks:** a coloured verdict, GPT's sentence and the photo it judged.
- **Warnings:** one sentence from GPT for each problem, newest on top, with the bench camera's picture from that moment.

Nothing to install: it is Python's own web server. Put the browser window where the engineer can see it.

## What GPT sees

GPT reads each phrase from its words alone. When it writes a script it also gets the top-down camera's newest picture and where the jaws are. `views.py` (both cameras, twice a second, for the page and for GPT) was tried from 2:05 to 2:16 PM and taken out: see "Tried and taken out" below.

## Checking joints

`joint_check.check_now(views, screen)` runs the `checks` lane on the top-down camera's newest frame and puts the result on the page: a coloured PASS, WARN, FAIL or UNCLEAR, GPT's sentence with where each fault is, and the photo it judged. `photos=[...]` checks given photos instead, such as the hold lane's frames of both sides. It takes about 3 to 4 s. "I'm done" runs it: see the table below.

## What reaches the arm

| The engineer says | What happens |
| --- | --- |
| A fixed move, in any words: "grab it", "bring it down a bit", "more to the left", "towards me two centimetres" | GPT (`gpt-6.3-astra`) reads the phrase and picks one of the `hold` lane's actions: grip, release, put down, closer, further, left, right, lower, higher, with a distance in mm that GPT chooses (Raphael, 2:39 PM), done as one move |
| "Let go", "release", "I've got it" | The jaws open where they are, into the engineer's hand. Raphael's decision, 2:27 PM |
| "Put it down", "set it down" | The arm lowers the thing to the bench, opens the jaws and goes back to the hold spot |
| Anything else for the arm: "pick up the marker", "pass me the screwdriver", "get out of the way" | GPT writes the whole move as a short script in one reply, and the arm runs it line by line. See below |
| "I'm done", "check for me", "is it OK" | The arm lifts what it holds as high as it can under the top-down camera, the picture goes to the `checks` lane, the verdict shows on the page, and the arm brings the board back. If the check says the solder side faces away, the arm turns the board over and looks again. Ran on the real arm at 2:43 PM, without the turn-over |
| The word "stop", anywhere | `holder.stop()` at once, with no wait for GPT, even while a move runs. Queued phrases are dropped |
| Another way to say stop, such as "hold on, don't move" | GPT reads it as stop and the arm freezes as soon as GPT answers |
| Something no small arm can do, such as "solder this" | GPT says so in one sentence on the page |
| Talk that isn't for the arm | GPT answers "none" and nothing moves |
| "Jarvis, jerk it a little" | The easter egg in `easter.py`: the jaws bob up and down |
| "arm, ..." such as "arm, show me the board" | The older way: GPT drives the arm turn by turn through the `agent` lane. Slow, and it never finished a move on the real arm. With something in the jaws it goes to the script |

### The one-shot script

Raphael asked for this at 2:14 PM, to cut the wait: GPT gets a few code lines it may write, and writes the whole move at once. `plan()` sends the phrase, where the jaws are and the top-down picture. GPT answers with lines such as:

```
open()
go(324, 103, 70)
go(324, 103, 15)
close()
go(324, 103, 119)
say("I picked up the marker.")
```

`App.script()` runs them through the `hold` lane, so every `go()` is asked of the arm first and runs at the hold lane's speed cap. Since 2:37 PM `open()` opens the jaws where they are, and `put_down()` lowers to the bench first. `roll(d)`, `tilt(d)` and `swing(d)` turn one joint each: the wrist's roll, the wrist's pitch and the base. A line the arm can't run ends the script, and GPT explains on the page.

What the real arm did with it on 20 Dec, with the iPhone above the bench:

| Time | Said | What happened |
| --- | --- | --- |
| 2:22 PM | "Pick up the screwdriver", twice | GPT wrote only `say("The screwdriver is beyond my reach.")`. Nothing moved |
| 2:23 PM | "Grab the screwdriver", after it was moved near the jaws | Six lines in 5.3 s. The arm went to x 292, y -13, down to 15 mm and closed on nothing: the screwdriver lay across the jaws |
| 2:23 PM | "Pick up the marker" | Six lines in 6.1 s. The arm went to x 324, y 103, down to 15 mm, closed on the marker and lifted it to 119 mm |
| 2:25 PM | "Hold the screwdriver", held between the jaws | `close()`. The jaws gripped it |
| 2:25 PM | "Move the screwdriver to the left" | `go(300, 70, 160)`, with the screwdriver in the jaws |
| 2:26 PM | "Pass me the screwdriver" | `go(295, -100, 120)` |
| 2:35 PM | "Pick up the screwdriver", three times | Twice GPT wrote only `say("Please place the screwdriver on the bench and move your hand clear.")`. The third time, six lines in 4.4 s: the arm went to x 248, y -106, down to 15 mm and closed on nothing. The phone's stand had been nudged, so the fixed picture scale was off (about 60 mm, judged from the picture) |
| 2:36 PM | "Okay, give me the screwdriver", with it in the jaws | GPT wrote only `say("I can put the screwdriver on the bench, but I can't release it into your hand.")`. Its instructions forbade letting go off the bench. Changed at 2:37 PM |
| 2:41 PM | "Point the component to where my fingers are pointing to" | `say("I can't point the component back toward the arm's base.")`. Nothing moved |
| 2:41 PM | "Rotate the component", with it in the jaws | `roll(90)` in 3.0 s. The wrist turned a quarter turn with the component held (the joint read -78 before and +12 after). The first turn on the real arm |

What we learned:

- **The jaws close sideways**, across the line from the arm's base to the jaws. A long thing is gripped only if it points along that line. GPT was told to ask the engineer to turn it. That made it refuse too often, so since 2:32 PM it tries anyway, at the thinnest part.
- **A fixed picture-to-mm scale breaks when the phone moves.** With 1.4 pixels to a mm, measured from the marker pick-up, GPT found things to within about 10 mm. The stand was nudged at about 2:30 PM and the 2:35 PM pick-up missed. Since 2:36 PM GPT measures from the jaws in each picture, which it can see and whose place it is told. No pick-up has been tried since.
- **GPT refused plain requests** until its instructions said to act: "give me the screwdriver", "pick up the screwdriver" with a hand in the picture. Raphael at 2:37 PM: "why is gpt rejecting simple safe requests?" It is now told that the engineer is watching, the arm is slow and "stop" freezes it, and to do the nearest thing it can when it can't do a request exactly.
- A script takes 3 to 6 s to write. The first one of a run took 13 s.
- GPT does not look again after the script. It can't tell whether the jaws hold the thing, beyond the jaws stopping short.
- With no top-down picture (the app was started with the arm's own camera), GPT is told it can't see the bench and only does moves that need no picture.

GPT chooses among those actions and lines. Every move is still one the `hold` lane asks the arm about first. `INTENT_MODEL` in the environment picks another model for reading phrases. If GPT can't be reached, the app falls back to the few fixed phrases the `hold` lane knows.

**How long it takes:** about 4 s from the end of a sentence to the arm moving, for a fixed move: 0.4 s to hear the pause, about 1 s for the speech model and about 2.6 s for `gpt-6.3-astra`. On 25 phrases, `gpt-4.1-mini` read them as well in 1.7 s. A script adds 3 to 6 s.

**Tried and taken out, 2:10 to 2:16 PM:** sending both camera pictures to GPT with every phrase (`views.py`), and reading the arm's own camera twice a second for the page. Each phrase got slower, GPT read "hold the component" as a free task, and Raphael asked for the first-person view to go. The page shows the top-down camera only.

After a command fails, the phrases queued behind it are dropped. When the phrases end (a `VOICE_FILE` recording runs out), the app finishes what was asked before it quits. A failed GPT run shows GPT's own reason. A `Problem` from the arm, a camera or the mic goes through GPT first, and if GPT can't be reached the plain reason shows.

### The real-arm test, 2:33 to 2:44 PM

Raphael spoke at the arm, with the iPhone above the bench. Two runs: 39 phrases heard and 15 ignored as talk, then 29 heard and 16 ignored. The table has the fixed moves and the check. The script lines are in the table above.

| Time | Said | GPT read it as | What happened |
| --- | --- | --- | --- |
| 2:34 PM | "Okay, hold the component" | hold it | Gripped |
| 2:34 PM | "Okay, move it to the left. Get it out of the way of my hand." | left | 10 mm. Too little |
| 2:34 PM | "Ah, let go, let go" | let go | The jaws opened where they were |
| 2:36 PM | "Hold this component", nothing between the jaws | hold it | Closed on nothing, opened again, and GPT said so on the page |
| 2:38 PM | "Move it more, move it more to my head" (hand) | closer x 2 | 20 mm closer |
| 2:39 PM | "Move up then, CM" (ten cm) | higher x 10 | 100 mm higher, in ten steps |
| 2:40 PM | "Move it to the right" | right 40 mm | 40 mm in one move. From here GPT picks the distance |
| 2:41 PM | "To the right for about 120 mm" | right 120 mm | 120 mm in one move |
| 2:41 PM | "Okay, move it up 10 cm" | higher 100 mm | 60 mm: it stopped at the 220 mm fence |
| 2:42 PM | "Okay, put the component down", after the quarter turn | put it down | Lowered, let go, back to the hold spot |
| 2:43 PM | "Wait, I'm done. Inspect the component." | stop | The arm froze: "Wait" read as stop |
| 2:43 PM | "Inspect the component. I'm done." | check the joints | The arm lifted the board to 220 mm, the check answered in 3 s: UNCLEAR, the solder side isn't facing the camera. The arm brought the board back |

Changed after this test, and not yet run on the real arm:

- "Wait," or "Okay," that only opens a longer request no longer reads as stop.
- When the check says the solder side faces away, the arm turns the board over (`holder.flip()`, a half turn of the wrist), looks again and turns it back.
- `swing()` and `tilt()` had their directions worked out from the arm's joint readings: a positive swing goes to the arm's left, a positive tilt tips the jaws up. Neither has run. `roll()` has.
- The speech model gets the bench's words as hints ("let go", "my hand", "screwdriver"), and GPT is told that "head" is usually "hand".

### The real-arm test, 2:54 to 3:03 PM

After the station was reset, with Raphael in front of the jaws ("closer to me" is now away from the base).

| Time | Said | What happened |
| --- | --- | --- |
| 2:55 PM | "Okay, move the arm towards me", "Move the arm up" | 40 mm each, the right way round |
| 2:56 PM | "Move the arm towards me, fully extended" | 20 mm: it stopped at the 360 mm fence. "Up a bit more" was refused at the 220 mm fence. I moved both fences out to what RUA calls reachable |
| 2:56 PM | "Okay, rotate 90 degrees towards the right" | `roll(-90)` |
| 2:57 PM | "Inspect it", twice | Lifted to 220 mm. UNCLEAR both times: too far for the top-down camera to judge |
| 3:01 PM | "Jarvis, jog it a little" (jerk) | Not heard as the easter egg. It now is |
| 3:02 PM | "Fully extend the arm" | `go(450, 0, 160)`. The arm went there, then **lost its controller, faulted and fell to the bench**. See `projectx/hold/README.md`. The arm is now kept within what it has held: about 365 mm out |

Added after 2:58 PM, when Raphael asked for the arm to be fun too: a fist bump ("Fist my bump!", from Project Hail Mary), a high five, a wave, a nod, a shake of the head and a dance, which GPT writes from the same script lines plus `fist()`. Checked on the simulator at the `hold` level. Not yet run on the real arm.

### After the fall: 3:05 to 3:29 PM

- **3:05 to 3:22 PM:** the arm answered and dropped out several times, with its gripper camera. From 3:22 PM it stayed up.
- **3:09 and 3:23 PM:** the app would not start: "the arm found no spot where it can hold a board and also lower it". The arm had been folded with its jaws up, RUA's solver kept them up at the hold spot, and from that far pose its search stalled under 1 mm short and answered "not within tolerance". Fixed at 3:25 PM (`find_spot()` tries jaw angles of its own, `fits()` accepts 2 mm), checked against the real arm without moving it.
- **3:18 PM, simulator:** 23 typed phrases through the app, all handled: hold, towards me, a touch lower, left 5 cm, up 10 cm, rotate, tilt, "fully extend the arm" (stopped at 335 mm out, 255 mm up), back to the middle, "I'm done" (lift to 320 mm, verdict in 4 s), a wave with the part held, put down, fist bump, high five, nod, dance, the easter egg, "stop" in the middle of it, and "Wait, I'm done. Inspect it." read as a check.
- **3:26 PM, real arm:** started and went to a hold spot 280 mm out. "Hold the screwdriver" gripped it. "Pass me the screwdriver": `open()`, the jaws let go in place. "Move the arm towards me": 40 mm. **"Fist bump": `fist()`, out to 360 mm, back, `open()`, "Fist my bump!"**, the first gesture on the real arm. "Jarvis, jerk it a little" bobbed the jaws, and "stop, stop, stop" froze them in the middle.
- **3:33 to 3:40 PM, real arm, fist bump and high five with no GPT call:** they start the moment the phrase is heard. High five 3.3 s. Fist bump 11.2 s, three times: too slow, because RUA moves the jaws at about 23 degrees a second whatever speed is asked, and shutting and opening them is 7.5 s of it. From 3:40 PM the jaws close 60% of the way (`FIST` in the hold lane): 4.7 s on the simulator.
- **The same run, with a marker and then a screwdriver held:** "fully extend the arm" went to 360 mm out and held, the first real run of the stretch limit. "Move the arm up and inspect the marker": up to 220 mm, `roll(90)`, `roll(-90)`. "Move to where the screwdriver is": GPT sent the jaws to (296, 168). "Pick up the screwdriver": GPT said it was out of reach and asked for the handle between the jaws. "Put that screwdriver into the cup": above the cup, down to 165 mm, `open()`, back up. The engineer: "close enough". "We are done. Reset": back to (200, 0, 200).

### Faster, and a grid for GPT: 3:50 to 4:05 PM, simulator only

The arm dropped out again at 3:44:56 PM. It is the Raspberry Pi, not our moves: `TODO.md` has the evidence. Raphael, 3:50 PM: "Run the sims for now. keep improving on the speed."

| What changed | Before | After | Switch |
| --- | --- | --- | --- |
| GPT thinks less on every call (`reasoning effort low`, the least `gpt-6.3-astra` takes). Same answers on 12 phrases and 4 plans | reading 3.9 s, script 4.4 s | reading 2.7 s, script 3.5 s | `GPT_EFFORT` |
| A whole phrase that means one thing ("hold this", "lower", "to the left", "let go", "put it down", "check for me": `QUICK`) acts with no GPT call. Anything else still goes to GPT, in any words | about 3 s wait | no wait | `QUICK_PHRASES=0` turns it off |
| With the arm at rest, GPT starts the script when the phrase is heard, while it still reads what the phrase means. Costs one extra GPT call for each phrase heard | "rotate it 90 degrees" started about 6 s after it was said | 3.0 s | `DRAFT_EARLY=0` turns it off |
| Moves run faster (the hold lane's `SPEED` and `FREE_SPEED`) | 30 degrees a second | 40 with a part, 60 with empty jaws | |
| Fist bump: no GPT, one job, jaws close 60% of the way | 6 s wait, then about 20 s | starts at once, 4.7 s | |

Checked on the bench simulator at 3:57 PM, 21 typed phrases through the app, all handled. Not yet run on the real arm: every row above but the first fist bump.

**GPT took the arm's own camera for the component** (Raphael, 3:45 PM). From above, the wrist camera is a bare square circuit board with a lens, right over the jaws. `PLAN` and the joint check's prompts now say it is part of the arm and never the thing to judge or pick up.

**A grid in the arm's own mm, drawn on the picture** (`projectx/camera/grid.py`). Raphael, 3:50 PM: "the positioning is tough because we only have a 2d image, is there a reference object that we can provide to help? we have a ruler". Two marks on the bench at places the arm knows, such as the ends of a ruler taped to the mat, go in `.env` as `BENCH_MARKS`. The app then draws lines every 50 mm, labelled x and y, on the picture GPT plans from and on the page. On one saved picture GPT placed four things 4 mm off on average with the grid (worst 7 mm), and 18 mm off without it (worst 81 mm), three tries each, against my own reading of the pixels. `BENCH_MARKS` is not set yet: the marks need the real arm, to touch two spots on the mat.

Still true: at 1280 x 720 from above, a solder joint is a few pixels wide, so expect UNCLEAR from the check even with the right side up.

### Live again, the grid calibrated, and "reset": 4:02 to 4:18 PM

- **4:02 to 4:08 PM, real arm:** the phrases the arm knows ("Release it", "Closer") moved it with no wait for GPT. "Hold this component" took one GPT reading of 2.6 to 3.0 s. Moves of 40 mm went out to 360 mm and held.
- **4:09 PM, real arm, calibrating the grid:** the team stuck two white stickers on the mat, 400 mm apart. The arm held its closed jaws at seven known spots, slowly, and the top-down camera took a picture at each. The jaw tips could be read in four of them (the arm's own camera hid the other three). The fit puts those four within 0.5 mm, with 1.28 pixels to a mm, the picture turned 7.8 degrees from the arm's axes and the phone about 600 mm up. The stickers are at x 303, y -111 and x 335, y 288, and they are the two marks in `BENCH_MARKS`. If the phone or the mat moves, the marks are wrong: read the stickers' new pixels from a saved picture and change the two pixel pairs.
- **4:15 PM, real arm:** the page shows the grid. Not yet seen: GPT placing the jaws over a thing by the grid.
- **"Reset":** "reset", "reset the arm", "go home" or "home position" now takes the arm straight back to the hold spot with no GPT call. It keeps what it holds. Before this GPT wrote `go(200, 0, 150)`, which isn't where the arm starts. On the simulator at 4:17 PM it took 1 s, with a part and without. Not yet run on the real arm.

### The last real-arm test, 4:15 to 4:20 PM, and what it showed

About 20 spoken requests with a component in the jaws, the grid on. No fault, no drop-out, and "stop" froze the arm mid-move both times it was said.

- **A pause in the middle of a sentence makes two commands.** "Rotate the component." then "180 degrees." came as two phrases, and the arm rolled 90 and then 180 degrees, 270 in all. "Rotate the arm." then "90 degrees." gave a swing of 30 and a roll of 90. It happened three times in five minutes. The `voice` lane ends a phrase after a pause of 0.4 s. `VOICE_END_SECONDS=0.7` in `.env` makes the pause longer: each command then answers 0.3 s later. Not yet tried with speech. Until then, say the command in one breath.
- **The team's own wording missed the list of known phrases**, so "Bring the component towards me" and "Bring it up" each waited 2.5 to 3.0 s for GPT. Those wordings are in the list now.
- **"Reset" went to x 200, y 0, z 150**, not to the hold spot. Fixed above. The fix has run on the simulator only.
- **"Tilt the component 180 degrees"** gave a tilt of 45, the most a script may tilt. To turn a board over, say "rotate", which rolls it.
- **"Okay, hold on"** was read as stop. The arm was still, so nothing happened, but said during a move it will freeze the arm.
- **GPT's waits:** a reading took 2.5 to 3.5 s. A script was ready 0.8 to 2.1 s after its reading when it was drafted early, and 3.5 to 4.7 s after when the phrase had waited in the queue.
- **Dropping into a cup:** on a picture taken at 4:23 PM, with the cup's true middle at about x 280, y 150 and its rim about 41 mm in radius, GPT aimed at x 300, y 155 three times out of three: 20 mm off, because it reads the rim, which stands 95 mm up and so looks further out. One more sentence in the grid prompt (aim at the cup's bottom) brought that to x 288, y 160, about 12 mm off. GPT only, no arm.
- **Not checked:** whether the two drops, "into the hole" at x 335, y 145 and "into the cup" at x 330, y 130, landed. Both opened the jaws 150 mm up. The camera gave a black picture when read at 4:21 PM, after the test, so the phone must be looked at before the next run.

### The final real-arm run, 4:28 to 4:50 PM

Build `8417d84`, the code as frozen. 188 phrases heard in a loud room, most of them not for the arm and ignored. No fault, no drop-out and no error from RUA or OpenAI in 22 minutes.

- **"Reset" on the real arm:** four times, 1.4 to 1.7 s each, back to the hold spot with no GPT call.
- **Known phrases:** "Hold this" acted with no wait for GPT. The new wordings ("bring the component towards me", "bring it up") were not said in this run, so on the real arm they are still untried.
- **GPT scripts:** 22 written and run, among them "fully extend" (stopped at 360 mm out, its limit), "20 degrees to the left" (a swing of -20) and "set up the cup like a basketball hoop" (a move and a 45-degree tilt).
- **"Stop"** froze the arm five times.
- **One grip closed on nothing** ("hold this cup" with no cup between the jaws): the jaws opened again and the page said so.
- **The room's announcements were heard as phrases.** GPT read them as not for the arm, at one GPT reading of 2.5 to 3 s each. Whether they slowed the engineer's own requests wasn't measured.

## What other lanes may call

Nothing. This lane only calls the others.

## Run it

```sh
uv run python -m projectx.app                      # listen to the mic, open the page
uv run python -m projectx.app --typed              # type in the terminal in place of speaking
VOICE_FILE=fixtures/voice-commands.m4a uv run python -m projectx.app   # a recording plays the engineer
uv run python -m projectx.app --sim-part           # the bench simulator's hand gives the arm a part to grip
uv run python -m projectx.app "show me the board"  # one request to GPT, then quit
./scripts/real_arm.sh uv run python -m projectx.app --real-arm   # the full test. Someone must watch the arm
```

It needs `OPENAI_API_KEY`, `CAMERA_OVERHEAD` and `CAMERA_WRIST` in `.env`, and an arm. With the simulator: start `./scripts/sim.sh bench` in another terminal and run with `CAMERA_OVERHEAD=sim_overview CAMERA_WRIST=sim_wrist` in front of the command. If it can't start, the page still opens and shows why, and stays open until Ctrl+C.

The arm goes home and powers off when the app quits, including on Ctrl+C.

## To do

- Decide with the team whether "arm" is the right wake word for GPT, or whether GPT should get nothing from the mic at all.
- "Check for me" isn't a hold command yet, so it goes nowhere while the board is held.
- Run on the simulator at 1:25 PM with `fixtures/voice-commands.m4a`: every phrase was heard, "hold this" closed on nothing and GPT's warning showed with a picture, and "stop" ended a move. At 1:28 PM with `--sim-part`, the arm gripped the part, stepped down twice and closer, held still on "stop" and put the part on the bench. Not yet run on the real arm.
