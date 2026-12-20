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

`views.py` reads both cameras twice a second, for the page and for GPT. `Views(bench, screen).images()` gives the newest wrist and top-down frames as Responses API content items, each labelled, at low detail. A frame older than 2 s is left out, never sent stale. `HOW_TO_LOOK` is the prompt text that tells GPT to judge distances from them.

Tried at 2:05 PM with saved simulator frames and `gpt-6.3-astra`: the pictures add about 0.3 s to a 2.5 to 3.2 s answer. "Lower it to just above the bench" became 1 step from the words alone, and 5 steps (the most `intent()` allows) with the pictures. Wiring `images()` into `intent()` is the next change to `__main__.py`.

## Checking joints

`joint_check.check_now(views, screen)` runs the `checks` lane on the top-down camera's newest frame and puts the result on the page: a coloured PASS, WARN, FAIL or UNCLEAR, GPT's sentence with where each fault is, and the photo it judged. `photos=[...]` checks given photos instead, such as the hold lane's frames of both sides. It takes about 3 to 4 s. It isn't wired to a spoken phrase yet: that needs a "check" action in `intent()` in `__main__.py`.

## What reaches the arm

| The engineer says | What happens |
| --- | --- |
| A fixed move, in any words: "grab it", "bring it down a bit", "more to the left", "towards me two centimetres" | GPT (`gpt-6.3-astra`) reads the phrase and picks one of the `hold` lane's actions: grip, release, put down, closer, further, left, right, lower, higher, with a number of 10 mm steps |
| "Let go", "release", "I've got it" | The jaws open where they are, into the engineer's hand. Raphael's decision, 2:27 PM |
| "Put it down", "set it down" | The arm lowers the thing to the bench, opens the jaws and goes back to the hold spot |
| Anything else for the arm: "pick up the marker", "pass me the screwdriver", "get out of the way" | GPT writes the whole move as a short script in one reply, and the arm runs it line by line. See below |
| "Check for me", "is it OK" | The top-down camera's newest picture goes to the `checks` lane, and the verdict shows on the page. Wired, not tried on a real board |
| The word "stop", anywhere | `holder.stop()` at once, with no wait for GPT, even while a move runs. Queued phrases are dropped |
| Another way to say stop, such as "hold on, don't move" | GPT reads it as stop and the arm freezes as soon as GPT answers |
| Something no small arm can do, such as "solder this" | GPT says so in one sentence on the page |
| Talk that isn't for the arm | GPT answers "none" and nothing moves |
| "Jarvis, jerk it a little" | The easter egg in `easter.py`: the jaws bob up and down |
| "arm, ..." such as "arm, show me the board" | The older way: GPT drives the arm turn by turn through the `agent` lane. Slow, and it never finished a move on the real arm |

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

`App.script()` runs them through the `hold` lane, so every `go()` is asked of the arm first and runs at the hold lane's speed cap. `open()` and `put_down()` on a held thing both lower it to the bench first: a script never lets go in the air. A line the arm can't run ends the script, and GPT explains on the page.

What the real arm did with it on 20 Dec, with the iPhone above the bench:

| Time | Said | What happened |
| --- | --- | --- |
| 2:22 PM | "Pick up the screwdriver", twice | GPT wrote only `say("The screwdriver is beyond my reach.")`. Nothing moved |
| 2:23 PM | "Grab the screwdriver", after it was moved near the jaws | Six lines in 5.3 s. The arm went to x 292, y -13, down to 15 mm and closed on nothing: the screwdriver lay across the jaws |
| 2:23 PM | "Pick up the marker" | Six lines in 6.1 s. The arm went to x 324, y 103, down to 15 mm, closed on the marker and lifted it to 119 mm |
| 2:25 PM | "Hold the screwdriver", held between the jaws | `close()`. The jaws gripped it |
| 2:25 PM | "Move the screwdriver to the left" | `go(300, 70, 160)`, with the screwdriver in the jaws |
| 2:26 PM | "Pass me the screwdriver" | `go(295, -100, 120)` |

What we learned:

- **The jaws close sideways**, across the line from the arm's base to the jaws. A long thing is gripped only if it points along that line. GPT is told to ask the engineer to turn it.
- **GPT finds a thing from the picture to within about 10 mm** with the scale in `PICTURE`: 1.4 pixels to a mm, measured from the marker pick-up. It holds only while the phone stays where it was at 2:23 PM. Move the phone and the numbers in `PICTURE` are wrong.
- A script takes 3 to 6 s to write. The first one of a run took 13 s.
- GPT does not look again after the script. It can't tell whether the jaws hold the thing, beyond the jaws stopping short.
- With no top-down picture (the app was started with the arm's own camera), GPT is told it can't see the bench and only does moves that need no picture.

GPT chooses among those actions and lines. Every move is still one the `hold` lane asks the arm about first. `INTENT_MODEL` in the environment picks another model for reading phrases. If GPT can't be reached, the app falls back to the few fixed phrases the `hold` lane knows.

**How long it takes:** about 4 s from the end of a sentence to the arm moving, for a fixed move: 0.4 s to hear the pause, about 1 s for the speech model and about 2.6 s for `gpt-6.3-astra`. On 25 phrases, `gpt-4.1-mini` read them as well in 1.7 s. A script adds 3 to 6 s.

**Tried and taken out, 2:10 to 2:16 PM:** sending both camera pictures to GPT with every phrase (`views.py`), and reading the arm's own camera twice a second for the page. Each phrase got slower, GPT read "hold the component" as a free task, and Raphael asked for the first-person view to go. The page shows the top-down camera only.

After a command fails, the phrases queued behind it are dropped. When the phrases end (a `VOICE_FILE` recording runs out), the app finishes what was asked before it quits. When the jaws hold a board, GPT gets nothing: the page says to put the board down first. A failed GPT run shows GPT's own reason. A `Problem` from the arm, a camera or the mic goes through GPT first, and if GPT can't be reached the plain reason shows.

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
