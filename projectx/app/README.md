# app

Owner: Raphael2908 (Raphael)

The demo you run at the bench. It takes a request, hands it to the `agent` lane, shows every step on screen and prints the result with how long it took. Requests are typed for now. They will come from the `voice` lane once it exists.

## What other lanes may call

Nothing. This lane only calls the others.

## Run it alone

```sh
uv run python -m projectx.app                      # type requests one at a time
uv run python -m projectx.app "check my joints"    # one request, then quit
```

It needs what the `agent` lane needs: `OPENAI_API_KEY`, `CAMERA_OVERHEAD` and `CAMERA_WRIST` in `.env`, and an arm. With the simulator: start `./scripts/sim.sh` in another terminal and set `CAMERA_OVERHEAD=sim_overview` and `CAMERA_WRIST=sim_wrist`.

A real arm only moves with `--real-arm`, and only with a person watching it. The arm goes home and powers off when the app quits, including on Ctrl+C.
