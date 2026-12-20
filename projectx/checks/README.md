# checks

Owner: Raphael2908 (Raphael)

Are the solder joints good? GPT looks at photos of the solder side and reports gaps, bridges and too much solder. This is what we add on top of RUA: knowing what a good joint looks like. It needs no arm, so it works on any photo: a camera frame, or a phone picture if the arm can't show the board in time.

**Bowen's local detector, as an alternative.** `projectx/app/joint_check.py` sends "I'm done" to Bowen's solder-defect model (`projectx/inspection/`) when the app runs with `SOLDER_LOCAL=1` and SolderCheck is installed, and comes back here to GPT if it isn't or fails. This lane itself stays GPT only.

## What other lanes may call

```python
from projectx.checks import Check, check_joints

check = await check_joints([jpeg])          # one or more JPEG photos of the solder side
check.verdict      # "pass", "warn", "fail" or "unclear"
check.sentence     # one line for the engineer, with what to do next
check.faults       # [Fault(kind="bridge", where="between the 3rd and 4th header pins"), ...]
check.joints_seen, check.seconds
```

It raises `Problem` (the agent lane's) when GPT can't be reached or there is no photo.

## How the verdict is set

GPT says what it sees. The code sets the verdict, so the rule is the same every time. The faults come from `use-case-20-dec-26.md`:

| Fault | What it looks like | Verdict |
| --- | --- | --- |
| Gap | A gap or dark ring between the lead and the pad, or a pad the solder didn't wet | Fail |
| Bridge | Solder that joins two neighbouring pads | Fail |
| Too much | A big ball of solder in place of a small shiny cone | Warn: some joints need more, so the engineer decides |
| Other | Cracked, dull and grainy, or lifted | Warn |
| Can't see the joints | Too far, blurred, dark or the wrong side | Unclear, with what would help. Never a guessed pass |

Treating "too much" as a warning is Raphael's agent's suggestion, not a team decision. A person stays the final inspector.

The model is `OPENAI_MODEL` (default `gpt-6.3-astra`). Set `CHECK_MODEL` to try another for this check alone. Photos go at high detail.

## Run it alone

```sh
uv run python -m projectx.checks fixtures/PHOTO.jpg                  # one photo, or several
uv run python -m projectx.checks --bench "iPhone Camera"             # a fresh frame from the bench camera
```

## To do

- **Real joint photos in `fixtures/`.** None exist yet. Take phone photos of a soldered board, close up and sharp: some good joints, a bridge, a gap, and a ball of solder. Name them after what they show, such as `joints-bridge.jpg`.
- Say "check for me" to run it: `projectx/app/joint_check.py` shows the result on the page, but no phrase calls it yet.
- Tried at 2:04 PM on simulator frames with no joints in them: UNCLEAR, "hold the board closer to the camera with the solder side facing it", in 3 to 4 s. Not yet tried on a real joint.
- "Check for me" in the `hold` lane: carry the board to the bench camera and show both sides, then call `check_joints()` with both frames.
