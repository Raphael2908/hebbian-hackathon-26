# Solder inspection handoff for Raphael and Claude

Owner: Zhang Bowen (kimchidonkey)

This branch adds the local viewer and an optional connection to Raphael's app. Checking out this branch does **not** change the arm, launch the viewer or replace the existing GPT check. The owner of `projectx/app` can enable it after the offline rehearsal. Keep this branch separate from main.

## Before live testing

At the tested app revision `49b3346`, a single interpreted `put_down` can lower the board and call `open_jaws()` without a second confirmation. Raphael, please verify the confirmation step before enabling voice release. Test a single release request, cancellation, timeout and explicit confirmation with a simulated holder first. Keep voice release disabled during a live demo until that check passes. This branch makes no changes to the motion or release code.

## 1. Install the checker outside the app

Get the updated **SolderCheck.zip** from Bowen and unzip it to `~/Downloads/SolderCheck`. The ZIP supplies the ONNX model, thresholds, three board photos and a labelled public example. Those files are excluded from Git. If the folder is elsewhere, export `SOLDER_HOME` as its absolute path. Keep the folder intact.

Run on the Mac in Terminal. The initial setup downloads packages into a separate Python 3.12 environment using uv. The app keeps its own Python and dependencies.

```sh
cd "$HOME/Downloads/SolderCheck"
sh setup.sh
```

Wait for “Saved image and linked viewer tests passed.” To open the standalone viewer, run `.venv/bin/python viewer/station.py`. Press **3** for the overhead board, **4** for the public example and **Space** to repeat. Scroll to zoom, drag to pan, click a pin to lock, press **0** to fit, **H** for overlays and **F11** for full screen. Close this rehearsal window before linking to the team app.

## 2. Rehearse with the repo

Run from the repository root on `bowen/solder-inspection`. If the main checkout is in use, use a separate worktree. Do not use the shared sync script here because it targets main.

```sh
git branch --show-current
uv run python -m projectx.inspection --verify
uv run python -m projectx.inspection --app-test
```

The first test exercises the branch viewer on the supplied photos. The second tries the integration patch on a temporary copy of the app, or uses the existing hook if already present. It uses the real command listener, camera freshness logic and local results page with a fake holder, saved JPEGs, simulated speech transcripts and a mocked GPT fallback. It never runs the demo startup. Expect passes for stale frames, duplicate requests, an image returned to the browser, immediate stop and the original route with local inspection disabled. Running `uv run python -m projectx.inspection` on its own opens just the viewer.

**Limits of this test.** The Windows rehearsal substitutes the RUA SDK boundary. Confirm the Mac dependencies and run the two tests above on Raphael's Mac. No bench, real voice, GPT call or live robot was used for this rehearsal.

## 3. Raphael's app integration

With the app stopped and both tests passing, review the small patch. It changes only `App.listen` in `projectx/app/__main__.py`. Apply it once on the feature branch. If the dry run fails, keep the existing GPT path and adapt the hook to the updated listener. Do not force it.

```sh
git apply --check projectx/inspection/team-app.patch && git apply projectx/inspection/team-app.patch
uv run python -m projectx.inspection --app-test
```

If this passes, enable the hook for the next normal app launch in the same shell.

```sh
export SOLDER_LOCAL=1
```

- Keep the team's OpenAI transcription, camera reader and RUA controller. The viewer never acquires the camera, microphone or arm. Keep one camera reader.
- The stop check stays first. Exact phrases **Check my solder**, **Check joint**, **Check my joint** and **Check for me** with optional **Hey Jarvis** go to local inspection. Other wording follows the team's existing logic. A new non-inspection command cancels a pending local review. A check requested during movement is declined.
- The public interface is `from projectx.inspection import SolderLink, is_check`. For a recognised phrase, call `link.start(self.picture, self.screen, moving=busy)` on the existing event loop, then consume the phrase. A duplicate check is ignored. Call `link.cancel()` on interruption and `await link.close()` on exit. The hook never calls the holder or the agent for inspection.
- The checker collects up to three distinct JPEGs from the existing overhead feed. It needs two clear, steady views to agree. It opens the interactive viewer and sends the selected JPEG and a short verdict to `screen.check`. A model warning is circled in red. The browser's PASS label means **no visible flags**. WARN means an area needs review. UNCLEAR means retake the photo. No result is permission to move, release or power the board.
- The separate viewer processes frames locally. The team's normal speech and other GPT requests continue under the team's settings. No automatic cloud retry is made if a local review fails.

## 4. Bench rehearsal and rollback

The main arm app can move during startup even with typed input. Do not launch it to check installation. Before any powered movement, verify the correct arm is online, fresh state and feedback, a visible fresh wrist frame, a clear workspace, nobody holding the arm and a spotter ready to cut power. Use one controller and keep the iron away during movement.

Match Photo 3 with the fixed overhead camera. Show all four corners, focus on the pins, avoid glare and aim for 700 pixels along the short board edge. The minimum is 480. The 320 × 240 wrist feed cannot meet it. The earlier clamped picture failed framing and focus. Layout matches measure position only.

Run three consecutive inspections of the actual board and compare with a known bridge if available. If unreliable, keep magnification and show the public example separately. Report the Mac test results, whether both windows received a fresh result, and any remaining bench issue to Bowen.

For the next normal launch, `unset SOLDER_LOCAL` restores the default GPT route. To remove just the hook if still unmodified, run the following in the branch checkout.

```sh
git apply -R --check projectx/inspection/team-app.patch && git apply -R projectx/inspection/team-app.patch
```

The weights come from [ParsaVictor's YOLO26m](https://huggingface.co/ParsaVictor/pcb-solder-defect-detection-yolo26). The example comes from the [PCB dataset](https://huggingface.co/datasets/ParsaVictor/pcb-solder-defect-detection) under numeric123__SolderingShorted_, image 0016. Keep the ZIP within the team. Review the [upstream terms](https://huggingface.co/datasets/ParsaVictor/pcb-solder-defect-detection/blob/main/LICENSE.md) before redistributing the assets.
