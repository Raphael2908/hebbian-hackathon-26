# Grippy

**A third hand for the electronics bench.** Grippy is an SO-101 robot arm that holds a small circuit board while the engineer solders it, and does what they say. Built for the Physical AI Hackathon (Sun 20 Dec 2026, Singapore) with Hebbian's [RUA SDK](https://github.com/Hebbian-Robotics/rua) and OpenAI models. It was called Project X until the afternoon of the event, which is why the Python package is `projectx`.

## What it does

The engineer keeps the iron and the solder. Grippy holds the component, and listens.

| Say, in any words | Grippy |
| --- | --- |
| "Hold this" | Closes its jaws on the board the engineer puts there |
| "Closer to me", "a touch lower", "up 10 cm", "left" | Moves the board as far as GPT judges was meant, in one move |
| "Rotate it", "flip it over", "tilt it up" | Turns the board for a better angle on the joint |
| "I'm done" | Lifts the board to the camera and checks the solder joints for gaps, bridges and too much solder. If the solder side faces away, it turns the board over and looks again |
| "Let go" / "put it down" | Opens the jaws where they are / lowers the board to the bench first |
| "Stop" | Freezes the arm at once, without waiting for GPT |
| "Give me a fist bump" | Does. Also a high five, a wave, a nod and a little dance |

If something goes wrong, GPT tells the engineer in one sentence on the engineer's page, which shows that the mic is on, what it heard, the bench camera and every joint check.

## How it works

1. **Hear.** The laptop's microphone sends each phrase to OpenAI's `gpt-transcribe`, hinted with the words used at a bench.
2. **Decide.** GPT (`gpt-6.3-astra`) reads the phrase. A plain move becomes a direction and a distance in mm. Anything else becomes a short script written in one reply (`go`, `roll`, `tilt`, `swing`, `open`, `close`, `put_down`, `say`), planned from the top-down camera. Talk that isn't for the arm is ignored.
3. **Move safely.** The `hold` lane asks RUA whether each pose is reachable before it moves, at 30 degrees a second, and keeps the jaws within 330 mm of the shoulder. Twice on the day the arm's controller went offline and the arm dropped to the bench. We first blamed a long stretch, but the motor traces showed light loads, and the organiser confirmed the Raspberry Pi that runs the controller was at fault (see `TODO.md`, "Traps").
4. **Check.** "I'm done" sends a zoomed frame of the held board to GPT, which looks for each kind of bad joint and gives a verdict: PASS, WARN, FAIL or UNCLEAR (`projectx/checks/`). With `SOLDER_LOCAL=1`, a local solder-defect detector does the check instead (`projectx/inspection/`, by Bowen, using [ParsaVictor's YOLO model](https://huggingface.co/ParsaVictor/pcb-solder-defect-detection-yolo26); its weights aren't in this repo).

What we add on top of RUA is the bench: knowing what a good solder joint looks like, and how to hold a board for a person safely.

## Try it

```sh
uv sync
cp .env.example .env       # then add OPENAI_API_KEY
./scripts/sim.sh bench     # a simulated arm with a part to hold (needs a RUA checkout at ../rua)
CAMERA_OVERHEAD=sim_overview CAMERA_WRIST=sim_wrist uv run python -m projectx.app --typed --sim-part
```

On the real arm, with someone watching it: `./scripts/real_arm.sh uv run python -m projectx.app --real-arm`. Check solder joints in any photo, with no arm: `uv run python -m projectx.checks PHOTO.jpg`.

The code is in lanes under `projectx/`: `voice`, `app` (the page and the loop), `hold` (every arm move), `checks` (the joint check), `camera`, `agent` and `inspection`. Each has a README. `TODO.md` records what was tried on the real arm, the team's decisions with their times, and the traps we fell into. `AGENTS.md` is how four people and their coding agents built this in parallel.

## Set up your laptop

You need an Apple Silicon Mac on macOS 14+, or Linux x86-64 or ARM64 with glibc 2.39+ (Ubuntu 24.04 works). On Windows, use WSL2 with Ubuntu 24.04 and run everything inside it.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs the right Python for you.

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Accept the repo invite from GitHub (check your email), then get the code and install the pinned packages. The [GitHub CLI](https://cli.github.com/) is the quickest way to sign in.

   ```sh
   gh auth login
   gh repo clone Raphael2908/hebbian-hackathon-26
   cd hebbian-hackathon-26
   uv sync
   ```

3. Add the OpenAI key. Copy the template, then open `.env` and paste the team's key after `OPENAI_API_KEY=`. Git ignores `.env`, so the key stays on your laptop.

   ```sh
   cp .env.example .env
   ```

4. [Connect to an arm](#connect-to-an-arm), or start the [simulator](#simulator).

5. Check everything.

   ```sh
   uv run scripts/check_env.py
   ```

   It ends with `Ready.` when the SDK, the key and the arm all work. Each `FAIL` line comes with its fix. The script only reads from the arm and never moves it.

`uv sync` also installs RUA's `rua` command. Run it as `uv run rua ...` from this folder.

## Working together

All four of us push to `main` all day, each with a coding agent. Three habits keep that fast.

1. **Use `./scripts/sync.sh` in place of `git pull` and `git push`.** Run it bare to get the team's work. Run `./scripts/sync.sh "what changed"` to save yours and share it. It takes a few seconds. It tidies your Python, sorts out most clashes with teammates by itself, and refuses broken code, API keys and files over 20 MB.
2. **Stay in your lane.** Each of us owns one folder under `projectx/`, and our agents only edit our own folder. That's what stops four agents from overwriting each other.
3. **One laptop drives the arm at a time.** The person standing at the arm decides which. Everyone else builds against saved camera frames in `fixtures/` or the simulator.

Start every agent session by telling it to read `AGENTS.md`. Codex and Claude Code read it by themselves. It holds the rules above in full, plus the RUA facts an agent needs. To catch an agent up on everything else (the team's latest work, every doc and the open to-dos), type `$kt` in Codex or `/kt` in Claude Code, followed by the task.

If you run two agents on one laptop, give the second one its own copy of the repo with `./scripts/worktree.sh NAME`.

## Connect to an arm

At the event, the arm is plugged into a Raspberry Pi, which runs RUA's software for it. Our laptops never plug into the arm. They talk to RUA's server, and that server only takes calls from its own computer, so there are two ways in. Ask the organisers which one we have.

- **Through Hebbian RUA Cloud.** The Pi reports to RUA Cloud and we sign in there. This is what RUA's guide for events describes. Follow [Through RUA Cloud](#through-rua-cloud).
- **Through a tunnel to the Pi.** Only if the organisers give us a login for the Pi. Follow [Through a tunnel to the Pi](#through-a-tunnel-to-the-pi).

Two things follow from the Pi being the arm's computer:

- A USB camera goes into the Pi, not a laptop, and the organisers have to name it on the Pi's server. A phone needs no cable: see [Use an iPhone as a camera](#use-an-iphone-as-a-camera).
- Our code runs on our laptops, which have the microphone and the screen. It could run on the Pi, but we haven't tried. RUA's build for the Pi needs glibc 2.39 or newer (Raspberry Pi OS based on Debian 13, or Ubuntu 24.04).

### Through RUA Cloud

These steps follow RUA's [cloud quickstart](https://github.com/Hebbian-Robotics/rua/blob/v0.3.0/docs/cloud-quickstart.md). We couldn't test them before the event, because they need an account from the organisers.

**Where we are (20 Dec, 11:35 AM): connected.** The organisers approved Raphael's email. The dashboard shows our workspace, Goon Squad, and `uv run rua arms robots` lists one robot, `host4-robot5`, with one arm and one camera, `host4_arm5_wrist` (on the gripper). There is no overhead camera on the arm: ours is the USB camera on the laptop. `uv run scripts/check_env.py` passed the arm checks through the CLI and the SDK.

1. Open <https://app.hebbianrobotics.com>, sign in with the email the organisers have for you and accept the workspace invite. If it says "You're not on the beta list yet", that email isn't approved: ask the organisers to approve it.

2. Sign in, find our robot and select it.

   ```sh
   uv run rua auth login
   uv run rua arms robots
   uv run rua select ROBOT_ID
   uv run rua state
   ```

   `rua auth login` prints the API URL. You need it in step 3.

3. Give our Python code the same connection. The `rua` command remembers your sign-in, but the SDK doesn't, so it needs three lines in `.env`:

   ```sh
   RUA_API_URL=the API URL from step 2
   RUA_ROBOT=the robot ID from step 2
   RUA_API_TOKEN=a token from the command below
   ```

   ```sh
   uv run rua auth keys create --label "Grippy" --scope control
   ```

   The token is shown once. Treat it like a password. `rua auth token` also gives one, but it expires within the hour, and it prints JSON: the token is the `access_token` field. Don't use one for the demo.

4. Run `uv run scripts/check_env.py`.

**A shortcut for step 3:** `./scripts/real_arm.sh COMMAND...` runs one command with those three settings filled in, using a token that lasts under an hour, so nothing long-lived sits in `.env`. For example, `./scripts/real_arm.sh uv run scripts/check_env.py`. On 20 Dec at 11:54 AM this is how we first moved the real arm.

### Through a tunnel to the Pi

We haven't tried this on a real Pi. It rests on how RUA's server works: it only answers calls that arrive from its own computer, on its own port, and an SSH tunnel makes our calls arrive that way.

1. Get the Pi's address and login from the organisers.
2. Stop the simulator if it's running. Then open the tunnel in its own terminal and leave it open:

   ```sh
   ./scripts/pi_tunnel.sh USER@PI_ADDRESS
   ```

3. Keep `RUA_API_URL`, `RUA_ROBOT` and `RUA_API_TOKEN` commented out in `.env`. The Pi's server now answers at `http://127.0.0.1:8792`, where the simulator normally is. No sign-in is needed.
4. Run `uv run scripts/check_env.py`. Its last line says whether that address is the simulator or the real arm.

Only one laptop should hold the tunnel and drive the arm at a time.

### If the check says the versions differ

RUA releases almost daily, and the SDK should match the server's version. We pin `hebbian-rua==0.3.0`, the newest release on 19 Dec. If the arm's server runs something else:

1. Change the version in `pyproject.toml`.
2. Run `uv sync`.
3. Commit `pyproject.toml` and `uv.lock`, push, and tell the team to pull and run `uv sync`.

## Use an iPhone as a camera

If we have no USB webcam, a phone can be a camera. RUA streams it from a web page on the phone, so there's no app to install, and the phone doesn't have to be on the laptop's Wi-Fi. A tablet or a laptop webcam works the same way.

1. [Connect to the arm](#connect-to-an-arm) first.
2. Run the helper. A QR code opens on your laptop.

   ```sh
   uv run scripts/phone_camera.py
   ```

3. Scan the code with the iPhone's camera and open the link. Tap **Start streaming**, allow camera access and pick the rear camera.
4. The helper waits for the feed, then saves a frame to `snapshots/overhead-check.jpg` and opens it. Check that the view covers the whole work area.
5. Put `CAMERA_OVERHEAD=overhead` in `.env`. Our code reads the camera's name from there.

The camera is named `overhead` unless you pass another name, such as `uv run scripts/phone_camera.py bench_side`.

Set the phone up so the feed doesn't stop:

- Set Auto-Lock to Never (Settings, then Display & Brightness). Turn Low Power Mode off, because it locks the phone after 30 seconds.
- Plug it into power and turn on Do Not Disturb, so a call or a banner doesn't cover the page.
- Mount it looking straight down at the work area, and don't move it once the arm's positions are set.
- If the picture is sideways, tap **Rotate camera** on the phone's page.

What to expect:

- **It needs live video on the server.** The event's cloud arm should have it. Our simulator doesn't, so we couldn't try a real phone before the event. If the helper says the server refused the invite, tell Raphael.
- **The picture is 720p at 15 frames a second.** That's enough to find a board or a tool on the bench. It's too coarse to judge a solder joint from overhead.
- **Each invite lasts one hour.** If the feed drops, run the helper again. Make a fresh one just before the pitch.
- **The QR code and link are secrets.** Anyone holding one can stream as our camera. Don't post or photograph them.

## Simulator

The simulator is a virtual SO-101 with an overview camera and a wrist camera. Use it to test code without the arm. It's optional and takes about 10 minutes to set up, because it builds the RUA server from source. We've only tested it on an Apple Silicon Mac.

1. Install the build tools. On a Mac:

   ```sh
   xcode-select --install
   brew install rustup protobuf
   ```

   On Ubuntu, see RUA's [source install guide](https://github.com/Hebbian-Robotics/rua/blob/v0.3.0/docs/install-from-source.md#prepare-the-checkout).

2. Clone RUA next to this repo, at the version we pin.

   ```sh
   git clone --branch v0.3.0 https://github.com/Hebbian-Robotics/rua.git ../rua
   ```

3. Start it. The first run compiles for several minutes.

   ```sh
   ./scripts/sim.sh
   ```

   Leave it running and use a second terminal. Press Ctrl-C to stop it.

With no `RUA_API_URL` set, the `rua` command and the SDK both use the simulator at `http://127.0.0.1:8792`. Its cameras are named `sim_overview` and `sim_wrist`. Don't follow RUA's own simulator guide for v0.3.0: its example config is out of date and the server refuses it. `scripts/sim.sh` writes a config that works.

RUA's simulated scene is empty apart from the arm. `./scripts/sim.sh bench` starts it with our bench, which adds a holder and a small part the arm can grip. Then `uv run python -m projectx.hold --sim-part` runs the "arm holds the part while you solder" flow and measures how still the part stays. `projectx/hold/README.md` has the details.

To watch RUA's example agent drive the simulated arm, run this from the RUA checkout with your OpenAI key in `../rua/.env`:

```sh
cd ../rua
uv run --locked python examples/python/agent_quickstart.py --provider openai --no-record \
  --camera sim_overview --camera sim_wrist "Describe what you see. Keep the arm still."
```

## Safety

The arm can hurt someone. Clear its reach, watch the first moves and keep the power cutoff within reach. `uv run rua stop ARM` holds the arm where it is.
