"""The checks lane: are the solder joints good? GPT looks at photos of the solder side.

Other lanes may call:

    from projectx.checks import Check, check_joints

    check = await check_joints([jpeg])     # one photo or more: camera frames or phone pictures
    check.verdict     # "pass", "warn", "fail" or "unclear"
    check.faults      # [Fault("bridge", "between the 3rd and 4th header pins"), ...]
    check.sentence    # one line for the engineer, with what to do next
    check.seconds     # how long GPT took

This is what we add on top of RUA: knowing what a good joint looks like. The faults come
from use-case-20-dec-26.md: a gap between the lead and the pad, a bridge of solder onto the
next pad, and too much solder (a big ball). GPT reports what it sees, and the code below
sets the verdict, so the rule is the same every time:

    any gap or bridge   -> fail
    too much solder     -> warn (some joints need more, so the engineer decides)
    joints not visible  -> unclear (too far, blurred, the wrong side): never a guess

A person stays the final inspector. The check is a second pair of eyes, not a pass mark.
"""

import base64
import json
import os
import time
from dataclasses import dataclass, field

from projectx.agent import DEFAULT_MODEL, Problem

KINDS = ("gap", "bridge", "too_much", "other")
FAILS = ("gap", "bridge")  # always bad
WARNS = ("too_much", "other")  # the engineer's judgement

INSTRUCTIONS = """\
You inspect hand-soldered through-hole joints on a small circuit board for an electronics \
engineer, like a careful senior technician. You get one or more photos, taken by a phone or \
by a camera on a robot arm that holds the board. Look only at solder joints you can actually \
see.

If the robot arm is in the photo, it carries its own camera on top of its jaws: a bare \
square circuit board, about 35 mm across, with a round lens in the middle. That board is the \
arm's camera, never the board to judge, even though it looks like one. The board to judge \
is held at the tips of the jaws, past the camera. If you can't see a board there, say so.

Report each fault you see:
- gap: a gap or dark ring between the lead (the wire or the component's leg) and the pad or \
the solder, or a pad with no solder wetting it. The lead may still look held in place.
- bridge: solder that joins two neighbouring pads or pins that should be separate.
- too_much: a big round ball of solder that hides the shape of the lead and pad, instead of \
a small, shiny, concave cone.
- other: anything else clearly wrong, such as a cracked, dull and grainy, or lifted joint.

Say where each fault is in words the engineer can find on the board, such as "the 3rd \
header pin from the left" or "the top-right button's left leg".

Be strict about what you can see. If the photos don't show solder joints clearly enough to \
judge, because they are too far away, blurred, too dark or show the wrong side, set visible \
to false and say in the sentence what would help, such as "hold it closer to the camera" or \
"turn it over". Never guess a pass.

The sentence is one short line for the engineer, under 25 words: what you found and where, \
or that the joints you can see look good. A good joint is a small, shiny, smooth cone that \
wets both the lead and the pad."""

SCHEMA = {
    "type": "object",
    "properties": {
        "visible": {
            "type": "boolean",
            "description": "true if solder joints are clear enough in the photos to judge",
        },
        "joints_seen": {"type": "integer", "description": "how many joints you could judge"},
        "faults": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "where": {"type": "string"},
                },
                "required": ["kind", "where"],
                "additionalProperties": False,
            },
        },
        "sentence": {"type": "string"},
    },
    "required": ["visible", "joints_seen", "faults", "sentence"],
    "additionalProperties": False,
}


@dataclass
class Fault:
    kind: str  # gap, bridge, too_much or other
    where: str


@dataclass
class Check:
    verdict: str  # pass, warn, fail or unclear
    sentence: str
    faults: list[Fault] = field(default_factory=list)
    joints_seen: int = 0
    seconds: float = 0.0


def verdict(visible: bool, faults: list[Fault]) -> str:
    if any(fault.kind in FAILS for fault in faults):
        return "fail"  # a bridge or a gap is bad even when the rest is hard to see
    if not visible:
        return "unclear"
    return "warn" if faults else "pass"


async def check_joints(photos: list[bytes], *, note: str = "") -> Check:
    """Look at JPEG photos of the solder side. note adds context, such as which side it is."""
    from openai import AsyncOpenAI, OpenAIError

    if not photos:
        raise Problem("there is no photo to check")
    model = os.environ.get("CHECK_MODEL") or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
    content: list[dict] = [{"type": "input_text", "text": note or "Check the solder joints."}]
    for jpeg in photos:
        url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
        content.append({"type": "input_image", "image_url": url, "detail": "high"})
    started = time.monotonic()
    try:
        async with AsyncOpenAI(timeout=60) as openai:
            response = await openai.responses.create(
                model=model,
                instructions=INSTRUCTIONS,
                input=[{"role": "user", "content": content}],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "joint_check",
                        "schema": SCHEMA,
                        "strict": True,
                    }
                },
            )
    except OpenAIError as error:
        raise Problem(f"GPT couldn't check the joints ({type(error).__name__}: {error})")
    try:
        answer = json.loads(response.output_text)
    except ValueError:
        raise Problem(f"GPT's joint check wasn't readable: {response.output_text[:200]}")
    faults = [Fault(item["kind"], item["where"]) for item in answer["faults"]]
    return Check(
        verdict=verdict(answer["visible"], faults),
        sentence=answer["sentence"].strip(),
        faults=faults,
        joints_seen=answer["joints_seen"],
        seconds=time.monotonic() - started,
    )
