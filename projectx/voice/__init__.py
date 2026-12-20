"""Turns what the engineer says into text, one phrase at a time.

We read the laptop's microphone, cut the sound where the engineer pauses, and an OpenAI
speech model turns each piece into text. Sound goes to OpenAI and nowhere else, and none
of it is saved.

The microphone is read with the sounddevice package, not ffmpeg: on a Mac, ffmpeg drops
about an eighth of a microphone's sound (measured on 20 Dec), which makes speech choppy.

    async with contextlib.aclosing(phrases()) as heard:
        async for text in heard:
            ...

A phrase ends after a short pause, so "lower ... lower" comes as two phrases. Phrases
come in the order they were said.
"""

import array
import asyncio
import contextlib
import io
import math
import os
import re
import shutil
import wave
from collections import deque
from collections.abc import AsyncIterator, Callable

MODEL = "gpt-transcribe"  # OpenAI's current speech-to-text model. VOICE_MODEL overrides it
KEYWORDS = [  # the words we expect. They are hints to the model, not rules
    "hold this",
    "release",
    "closer to me",
    "further",
    "lower",
    "higher",
    "check for me",
    "put it down",
    "stop",
    "let go",
    "my hand",  # the model wrote "my head" twice on 20 Dec
    "to the left",
    "to the right",
    "rotate it",
    "I'm done",
    "screwdriver",
    "marker",
    "component",
    "Jarvis, jerk it a little",
    "fist bump me",
    "high five",
]
RATE = 16000  # samples a second, one channel, 16 bits each
FRAME_SECONDS = 0.03
FRAME_BYTES = int(RATE * FRAME_SECONDS) * 2
START_FRAMES = 3  # this many loud frames in a row start a phrase
END_SECONDS = 0.4  # this long a pause ends it. Shorter answers faster but splits slow speech
LEAD_SECONDS = 0.3  # sound kept from before the phrase, so its first word isn't clipped
SHORTEST_SECONDS = 0.2  # a shorter sound is a click, not a word
LONGEST_SECONDS = 8.0  # cut here even without a pause
ROOM_SECONDS = 3.0  # the room's loudness is the quiet end of this much recent sound
WARM_UP_SECONDS = 1.0  # no phrase starts in the first second: we're learning the room
LOUDER = 3.0  # a voice is at least this many times louder than the room
QUIETEST = 200.0  # and at least this loud, out of 32768
NOT_A_MICROPHONE = ("iphone", "ipad", "teams", "zoom")  # never picked unless named


class VoiceError(Exception):
    """The microphone or the speech model can't be used. The message says why."""


def _ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise VoiceError("ffmpeg is not installed. Run: brew install ffmpeg")
    return path


def _inputs() -> list[tuple[int, str]]:
    import sounddevice

    return [
        (number, device["name"])
        for number, device in enumerate(sounddevice.query_devices())
        if device["max_input_channels"] > 0
    ]


def microphones() -> list[str]:
    """The names of the microphones macOS sees."""
    return [name for _, name in _inputs()]


def _microphone(match: str = "") -> tuple[int, str]:
    inputs = _inputs()
    match = match or os.environ.get("VOICE_MIC", "")
    for number, name in inputs:
        if match and match.lower() in name.lower():
            return number, name
        if not match and not any(word in name.lower() for word in NOT_A_MICROPHONE):
            return number, name
    wanted = f'with "{match}" in its name' if match else "to use"
    names = ", ".join(name for _, name in inputs) or "none"
    raise VoiceError(f"no microphone {wanted}. macOS sees: {names}")


def find_microphone(match: str = "") -> str:
    """The microphone we'd use: the one named by `match` or VOICE_MIC, else the laptop's own."""
    return _microphone(match)[1]


def loudness(frame: bytes) -> float:
    samples = array.array("h", frame)
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


class Cutter:
    """Cuts sound into phrases. Each runs from where a voice starts to the next pause."""

    def __init__(self) -> None:
        self.room = 0.0  # how loud it is when nobody speaks. It follows the room
        self.level = 0.0  # how loud the last frame was
        self.speaking = False
        self._recent: deque[float] = deque(maxlen=round(ROOM_SECONDS / FRAME_SECONDS))
        self._lead: deque[bytes] = deque(maxlen=round(LEAD_SECONDS / FRAME_SECONDS))
        self._phrase: list[bytes] = []
        self._levels: list[float] = []
        self._loud = self._quiet = 0

    def feed(self, frame: bytes) -> bytes | None:
        """Take the next 30 ms of sound. Gives a whole phrase when one has just ended."""
        self.level = loudness(frame)
        loud = self.level > max(QUIETEST, self.room * LOUDER)
        if not self.speaking:
            self._lead.append(frame)
            self._recent.append(self.level)
            self.room = sorted(self._recent)[len(self._recent) // 5]
            if len(self._recent) < WARM_UP_SECONDS / FRAME_SECONDS:
                return None  # still learning how loud the room is
            self._loud = self._loud + 1 if loud else 0
            if self._loud >= START_FRAMES:
                self.speaking = True
                self._phrase, self._levels, self._quiet = list(self._lead), [], 0
            return None
        self._phrase.append(frame)
        self._levels.append(self.level)
        self._quiet = 0 if loud else self._quiet + 1
        too_long = len(self._phrase) * FRAME_SECONDS >= LONGEST_SECONDS
        # VOICE_END_SECONDS in .env makes the pause longer, for a speaker who stops mid-sentence
        pause = float(os.environ.get("VOICE_END_SECONDS") or END_SECONDS)
        if self._quiet * FRAME_SECONDS < pause and not too_long:
            return None
        if too_long:  # no pause in all that time: the room itself got louder
            self._recent.extend(self._levels)
        return self.end()

    def end(self) -> bytes | None:
        """Close the phrase being said, if any. Call it when a recording runs out."""
        voiced = (len(self._levels) - self._quiet) * FRAME_SECONDS
        phrase = b"".join(self._phrase) if voiced >= SHORTEST_SECONDS else None
        self.speaking = False
        self._phrase, self._loud = [], 0
        self._lead.clear()
        return phrase


async def _recording(file: str) -> AsyncIterator[bytes]:
    process = await asyncio.create_subprocess_exec(
        _ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-re", "-i", file,
        "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    try:
        while True:
            try:
                yield await process.stdout.readexactly(FRAME_BYTES)
            except asyncio.IncompleteReadError:
                break
        problem = (await process.stderr.read()).decode(errors="replace").strip()
        if await process.wait() != 0:
            raise VoiceError(f"can't play {file}. ffmpeg said: {problem[-300:] or 'nothing'}")
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


async def _live(microphone: str) -> AsyncIterator[bytes]:
    import sounddevice

    loop = asyncio.get_running_loop()
    frames: asyncio.Queue[bytes] = asyncio.Queue()

    def heard(data, count, when, status) -> None:  # runs on the sound system's own thread
        with contextlib.suppress(RuntimeError):  # the program is quitting
            loop.call_soon_threadsafe(frames.put_nowait, bytes(data))

    number, name = _microphone(microphone)
    try:
        stream = sounddevice.RawInputStream(
            samplerate=RATE,
            blocksize=FRAME_BYTES // 2,
            device=number,
            channels=1,
            dtype="int16",
            callback=heard,
        )
    except sounddevice.PortAudioError as error:
        raise VoiceError(f"can't open the microphone {name}: {error}") from None
    silent = 0
    with stream:
        while True:
            try:
                frame = await asyncio.wait_for(frames.get(), timeout=3)
            except TimeoutError:
                raise VoiceError(f"the microphone {name} stopped sending sound") from None
            silent = 0 if any(frame) else silent + 1
            if silent > 3 / FRAME_SECONDS:
                raise VoiceError(
                    "the microphone gives only silence. Allow your terminal to use it in "
                    "System Settings > Privacy & Security > Microphone, then start again"
                )
            yield frame


def sound(microphone: str = "", file: str = "") -> AsyncIterator[bytes]:
    """The sound in 30 ms frames, from a microphone or from a recording played at its own speed."""
    return _recording(file) if file else _live(microphone)


_openai = None


def _client():
    global _openai
    if _openai is None:
        from hebbian_rua.client.environment import load_environment
        from openai import AsyncOpenAI

        load_environment()
        if not os.environ.get("OPENAI_API_KEY"):
            raise VoiceError("OPENAI_API_KEY is not set. Put the team's key in .env")
        _openai = AsyncOpenAI()
    return _openai


async def transcribe(phrase: bytes) -> str:
    """The words in one phrase of sound, as `sound()` gives it."""
    recording = io.BytesIO()
    with wave.open(recording, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(phrase)
    model = os.environ.get("VOICE_MODEL", MODEL)
    if model.startswith("gpt-transcribe"):
        hints = {"keywords": KEYWORDS, "languages": ["en"]}
    else:  # the older models take a prompt and one language
        hints = {"prompt": ", ".join(KEYWORDS), "language": "en"}
    answer = await _client().audio.transcriptions.create(
        model=model, file=("phrase.wav", recording.getvalue(), "audio/wav"), timeout=15, **hints
    )
    return answer.text.strip()


async def phrases(
    microphone: str = "", *, file: str = "", say: Callable[[str], None] = print
) -> AsyncIterator[str]:
    """Each thing the engineer says, as text, until the caller stops asking.

    `microphone` is part of a microphone's name. `file` (or VOICE_FILE) is a recording to
    play in place of the microphone. `say` gets a line when a phrase can't be turned into text.
    """
    file = file or os.environ.get("VOICE_FILE", "")
    _client()  # no key: say so before the microphone opens
    answers: asyncio.Queue = asyncio.Queue()

    async def text_of(phrase: bytes) -> str:
        try:
            return await transcribe(phrase)
        except Exception as error:  # one lost phrase must not end the demo
            say(f"voice: lost a phrase ({type(error).__name__}: {str(error)[:150]})")
            return ""

    async def listen() -> None:
        cutter = Cutter()
        try:
            async with contextlib.aclosing(sound(microphone, file)) as frames:
                async for frame in frames:
                    if phrase := cutter.feed(frame):
                        answers.put_nowait(asyncio.create_task(text_of(phrase)))
            if phrase := cutter.end():
                answers.put_nowait(asyncio.create_task(text_of(phrase)))
            answers.put_nowait(None)  # the recording ran out
        except VoiceError as error:
            answers.put_nowait(error)

    listener = asyncio.create_task(listen())
    try:
        while (answer := await answers.get()) is not None:
            if isinstance(answer, VoiceError):
                raise answer
            text = await answer
            if re.search("[A-Za-z]", text):
                yield text
    finally:
        listener.cancel()
        while not answers.empty():
            if isinstance(answer := answers.get_nowait(), asyncio.Task):
                answer.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await listener


__all__ = ["VoiceError", "microphones", "phrases", "transcribe"]
