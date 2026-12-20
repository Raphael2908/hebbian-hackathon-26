# app

Owner: Raphael2908 (Raphael)

The demo at the bench. The engineer speaks. The arm holds the board, moves it and puts it down. When anything goes wrong, GPT tells the engineer in one sentence on a page in the browser.

## The engineer's page

The app opens one local page, http://127.0.0.1:8765/, in the browser. It shows only:

- **The mic:** a green, pulsing dot while it listens, and the last phrase it heard.
- **The bench:** a live picture from the bench camera (the simulator's overview camera on the simulator), renewed twice a second.
- **Warnings:** one sentence from GPT for each problem, newest on top, with the bench camera's picture from that moment.

Nothing to install: it is Python's own web server. Put the browser window where the engineer can see it.

## What reaches the arm

| The engineer says | Goes to |
| --- | --- |
| hold this, closer to me, further, lower, higher, release, put it down | The `hold` lane, straight away, with no GPT |
| anything with "stop" in it | `holder.stop()` at once, even while a move runs. Queued phrases are dropped |
| "arm, ..." such as "arm, show me the board" | GPT through the `agent` lane, only while the jaws are empty |
| anything else | Ignored, so talk in the hall moves nothing |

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
