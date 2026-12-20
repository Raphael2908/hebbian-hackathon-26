# hold

Owner: Raphael2908 (Raphael)

The arm is a third hand. It goes to a fixed hold spot with open jaws, the engineer puts a part between them, the jaws grip, and the arm stays still while the engineer solders. No GPT and no cameras are involved, so it needs no OpenAI key and each step takes about a second.

## What other lanes may call

```python
from projectx.hold import Holder, hold_session

async with hold_session() as holder:  # its own connection to the arm
    await holder.present()  # move to the hold spot with open jaws
    gripped = await holder.grip()  # close the jaws. False if they closed on nothing
    await holder.release()  # open the jaws

holder = Holder(bench.client, bench.arm_name)  # on a connection the agent lane already has
```

- A move that doesn't finish raises `Problem`, the agent lane's.
- The arm moves only inside `present()` and when the session ends. It never moves while it holds a part.
- `holder.gripping` says whether the jaws hold something now.
- `hold_session()` enables the arm. On the way out it sends the arm home and powers it off, like the agent lane's `connect()`. A real arm needs `real_arm=True`.

## Run it alone

```bash
./scripts/sim.sh bench                       # in its own terminal: the simulator with a part
uv run python -m projectx.hold --sim-part    # a stand-in hand gives the part, and the hold is measured
uv run python -m projectx.hold               # you play the engineer: Enter grips, Enter releases
uv run python -m projectx.hold --real-arm    # the same on the real arm. Someone must watch it
```

`--sim-part` prints how far the part moved while it was held for 10 s and while it was pushed with 1 N, then `PASS` or `FAIL`. On 20 Dec it passed: 0.00 mm at rest and under 1.5 mm under the push.

## What the simulator showed

Found on 20 Dec, on the simulator only.

- **The jaws can't be held level.** With the jaws pointing straight forward, the arm couldn't reach any spot we tried in front of it (160 to 360 mm forward, 80 to 240 mm up). At the hold spot they point about 45 degrees down and forward, and they close left to right.
- **A move needs a jaw angle.** RUA refuses a position on its own ("A pose goal requires an orientation"). `present()` asks `preview_pose` for an angle the arm can reach.
- **The point RUA steers sits against the fixed jaw, not midway between the jaws.** A 20 mm part ends up with its centre 11 mm to one side of it. Code that picks a part up has to allow for that.
- **Picking the part off the holder from above failed** in the one try: the jaws knocked it over, most likely because of that offset. That is why the engineer hands the part to the arm.
- **The simulated grip is firmer than a real one.** With MuJoCo's default settings the gripped part crept out of the jaws at about 0.25 mm a second, so `scripts/sim_bench.xml` turns on `noslip_iterations`.

## What the simulator can't tell us

Check these on the real arm before the demo. None is measured yet.

- **Heat.** The jaws are printed plastic. Grip the part well away from the joint being soldered.
- **Grip strength and wobble.** The simulator's grip and joints are stiffer than real servos. Press on a held part with a cold iron and see how far it moves.
- **Holding for minutes.** The servos warm up while they hold. Keep parts light and the hold spot close to the base.
- **The hold spot.** `HOLD_SPOT_MM` in `__init__.py` is 200 mm in front of the base and 200 mm up. Move it to where the engineer's hands are comfortable.

## To do

The use case this lane serves is in `use-case-20-dec-26.md`. Against that walkthrough, this lane still lacks:

- **Step moves while it holds the board:** "closer to me" and "lower", one small step for each word, with limits so the board never reaches the bench or the engineer. Today the arm never moves while it holds a part.
- **"Put it down":** lower the board to the bench, then open the jaws.
- **"Check for me":** carry the board to a fixed spot in front of the camera and show both sides. The simulator reported jaw angles from 20 to 340 degrees as reachable, which is enough for a half turn, but nobody has tried it with a part in the jaws.
- **A board in the simulator.** The simulated part is a 20 mm block, not a thin 4 cm board gripped by its edge.
- **Spoken commands.** Today Enter grips and releases. The `voice` lane doesn't exist yet. A misheard word must never move the arm while someone solders.
- **A run on the real arm.** Nothing here has moved it yet.
