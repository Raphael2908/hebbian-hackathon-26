# voice

Owner: Raphael2908 (Raphael)

Turns what the engineer says into text, one phrase at a time. It reads the laptop's microphone, cuts the sound where the speaker pauses and sends each piece to OpenAI's speech model `gpt-transcribe`. It needs no arm.

Sound goes to OpenAI and nowhere else. None of it is saved.

## What other lanes may call

```python
import contextlib
from projectx.voice import VoiceError, phrases

async with contextlib.aclosing(phrases()) as heard:
    async for text in heard:      # "Lower." then "Closer to me." and so on
        ...
```

| Name | What it does |
| --- | --- |
| `phrases(microphone="", *, file="", say=print)` | An async generator. Gives each spoken phrase as text, in the order said, until you stop asking. `microphone` is part of a microphone's name. `file` plays a recording in place of the microphone. `say` gets a line when a phrase is lost |
| `transcribe(sound)` | The words in one piece of sound (16 kHz, one channel, 16 bits) |
| `microphones()` | The names of the microphones macOS sees |
| `VoiceError` | No OpenAI key, no microphone, or a microphone that gives only silence. The message says which |

Three settings, all optional, in `.env` or the environment:

| Setting | What it does |
| --- | --- |
| `VOICE_MIC` | Part of a microphone's name. Without it we use the laptop's own. A phone or a meeting app is never picked unless named |
| `VOICE_FILE` | A recording that every listener plays in place of the microphone. For work with nobody speaking |
| `VOICE_MODEL` | Another OpenAI speech model |

## How to use it with the arm

`by_voice()` in `projectx/hold/__main__.py` is the pattern to copy:

- Commands go into a queue and run one at a time, so "lower, lower, lower" said fast gives three steps.
- A phrase with the word "stop" empties the queue and goes to the arm at once, while the current move is still running.

## Run it alone

```sh
uv run python -m projectx.voice                    # print each phrase you say. Ctrl+C quits
uv run python -m projectx.voice --list             # the microphones. -> marks the one we'd use
uv run python -m projectx.voice --mic iphone       # pick a microphone by part of its name
uv run python -m projectx.voice --cut-only         # how loud the room is and where phrases end. Needs no OpenAI key
uv run python -m projectx.voice --file fixtures/voice-commands.m4a   # a recording in place of the microphone
```

Say the commands, with the arm: `uv run python -m projectx.hold --voice`. With the simulator and nobody speaking: `VOICE_FILE=fixtures/voice-commands.m4a uv run python -m projectx.hold --voice`.

`fixtures/voice-commands.m4a` is the Mac's own voice saying: hold this, lower, lower, closer to me, stop, put it down.

## What was measured, 20 Dec

| Check | Result |
| --- | --- |
| The recording through `gpt-transcribe` | All 6 phrases came back right: "Hold this.", "Lower.", "Lower.", "Closer to me.", "Stop.", "Put it down." |
| How fast | The text arrives 1.2 to 1.6 s after the word ends: 0.4 s to be sure the speaker paused, then 0.8 to 1.2 s at OpenAI |
| Spoken commands on the bench simulator | The arm gripped, stepped, stopped and put the part down from the recording. A "stop" said 0.6 s after "put it down" froze the arm part-way, still gripping |
| The room alone, laptop microphone, 1:15 PM | No false phrase in 35 s. The room measured about 300 to 400 out of 32768, so a voice must pass about 1000 |
| People talking next to the laptop, 8 minutes | 10 phrases of their talk became text. None was a command. So talk close to the microphone does get through |
| A person speaking to the laptop's microphone in the hall, 1:46 PM | Works. In 6 minutes it heard 57 phrases and wrote the commands down right. 40 of the 57 were talk that wasn't for the arm |
| Voice with the real arm, 1:46 PM | Works: spoken commands gripped a real component and put it down |

## Limits

- **It hears everyone.** Anything loud enough near the microphone becomes text. The `hold` lane ignores what isn't a command, but "stop", "lower" or "release" said by a neighbour would count. Keep the microphone close to the engineer. A phone works as a microphone: `VOICE_MIC=iphone`.
- **"Stop" takes over a second to reach the arm.** Keep the power cutoff within reach.
- **The first second is deaf.** We use it to learn how loud the room is. A recording needs a second of quiet at its start.
- **A phrase ends at a 0.4 s pause** (`END_SECONDS`). Someone who pauses mid-phrase gets two phrases. "Closer ... to me" still works, because "closer" alone is a command.
- **Mac only.** The microphone names and the permission message assume macOS.
- **We don't read the microphone with ffmpeg.** On this Mac, ffmpeg dropped about an eighth of the microphone's sound (42,000 of 48,000 samples a second arrived). The `sounddevice` package doesn't.

## To do

- Try it with a person speaking in the hall, and tune `LOUDER` and `END_SECONDS` in `__init__.py` if phrases are missed or split.
- A wake word, if background talk sets the arm off.

`VOICE_END_SECONDS` in `.env` sets how long a pause ends a phrase. It is 0.4 s when not set. On 20 Dec at 4:19 PM that split "Rotate the component. 180 degrees." into two commands: 0.7 gives a speaker time to pause mid-sentence, and each command answers 0.3 s later.
