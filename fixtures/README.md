# Fixtures

Saved camera frames and other small sample inputs, so lanes that only need an image can be built and run without the arm.

Save a frame from any connected camera:

```sh
uv run rua camera list
uv run rua camera snapshot CAMERA_NAME --out fixtures/CAMERA_NAME-what-it-shows.jpg
```

The two `sim-*.jpg` files are frames from the simulator's overview and wrist cameras. They are only there so code that opens an image has something to open. Replace them with real frames once the cameras are mounted.

`voice-commands.m4a` is the Mac's own voice saying the hold commands: hold this, lower, lower, closer to me, stop, put it down. Play it in place of the microphone with `VOICE_FILE=fixtures/voice-commands.m4a`.

Name each file after what it shows, such as `wrist-good-joint.jpg`. Keep files small: `scripts/sync.sh` refuses anything over 20 MB.
