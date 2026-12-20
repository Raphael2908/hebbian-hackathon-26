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
| Anything, in their own words: "grab it", "bring it down a bit", "towards me two centimetres", "let go" | GPT (`gpt-6.3-astra`) reads the phrase and picks one of the arm's actions: grip, put down, closer, further, lower, higher, with a number of 10 mm steps. The `hold` lane carries it out |
| The word "stop", anywhere | `holder.stop()` at once, with no wait for GPT, even while a move runs. Queued phrases are dropped |
| Another way to say stop, such as "hold on, don't move" | GPT reads it as stop and the arm freezes as soon as GPT answers, ahead of anything queued |
| Something the arm can't do, such as "move left" or "grab the screwdriver" | GPT says so in one sentence on the page |
| Talk that isn't for the arm | GPT answers "none" and nothing moves |
| "arm, ..." such as "arm, show me the board" | GPT drives the arm itself through the `agent` lane, only while the jaws are empty. Never run on the real arm |

GPT only chooses among those actions. It never moves the arm freely here, so every move is still one the `hold` lane checks first. `INTENT_MODEL` in the environment picks another model for this. If GPT can't be reached, the app falls back to the few fixed phrases the `hold` lane knows.

**How long it takes:** about 4 s from the end of a sentence to the arm moving: 0.4 s to hear the pause, about 1 s for the speech model and about 2.6 s for `gpt-6.3-astra`. On the same 13 phrases, `gpt-4.1-mini` took 1.8 s and got all 13 right, where astra got 11.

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
