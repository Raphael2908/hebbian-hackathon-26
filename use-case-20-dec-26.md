# The use case: the arm is the engineer's third hand

Written on 20 Dec at 11:30 AM. Raphael's decisions, the bad joints and the wow factor were added at 11:40 AM. This is the demo we are going for.

**Where it comes from.** The team filmed a 47-second walkthrough at the event at 11:25 AM. One teammate played the engineer and another played the arm with one hand. A marker stood in for the soldering iron, a pen for the solder and scissors for the cutters. The video isn't in the repo, because it shows people. Raphael confirmed the spoken commands. Which person says each line was matched from what the hands were doing, not from the voices.

## In one paragraph

An engineer soldering a small board needs three hands: one for the iron, one for the solder and one for the board. The arm is the third. It takes the board, holds it where the engineer wants it, moves it a little when asked, shows it to a camera to check the joints, and puts it down. The engineer's hands are full the whole time, so every command is spoken.

## What happens in the video

| About | The engineer says | The arm | The engineer |
| --- | --- | --- | --- |
| 0:00 | "Hold this" | Takes the board and holds it in the air, flat, with the solder side up | Hands the board over |
| 0:05 | "Soldering iron" | See the first open question | Is handed the iron |
| 0:06 | | Holds still | Solders: iron in one hand, solder in the other |
| 0:10 | "Release" | Opens its grip. The board fell onto the table | |
| 0:16 | "Hold it" | Grips the board again | Hands it back |
| 0:17 | "Closer to me" | Moves the board towards the engineer | |
| 0:19 | "Lower, lower, lower..." | Lowers the board a little for each "lower" and stops when the engineer stops | |
| 0:24 | | Holds still | Puts on flux, trims the extra leads, solders again |
| 0:32 | "OK, check for me" | Lifts the board to the camera. Shows the solder side, then the button side, then the solder side again | |
| 0:42 | "Is it OK?" | Answers out loud: "Yeah, OK" | |
| 0:46 | "Put it down" | Puts the board down | |

## The board

A 4 by 4 push-button keypad on a green board with a row of header pins along one edge. It is about 4 cm square, judged from the hand holding it, so measure it. Its joints are through-hole. The arm grips it by one edge.

## The commands

| The engineer says | What the arm does |
| --- | --- |
| "Hold this", "Hold it" | Closes the jaws on the board |
| "Put it down" | Lowers the board to the bench, then opens the jaws |
| "Release", "Let go" | Opens the jaws where they are (changed at 2:27 PM: it used to lower first) |
| "Closer to me" | Moves the board towards the engineer, by a distance GPT picks (changed at 2:39 PM: it used to be 10 mm) |
| "Lower" | Moves the board down, by a distance GPT picks: about 10 mm for a touch, 40 for a plain move, 250 at most |
| "Stop" | Freezes at once and keeps its grip |
| "Check for me", "Is it OK?" | Shows both sides of the board to the camera, checks the joints and says the answer |

The video has only "closer" and "lower". "Further" and "higher" are the obvious pair to each, but nobody said them.

## What each lane has to do

| Lane | Has today | Needs for this |
| --- | --- | --- |
| `voice` | Nothing. No folder yet | Hear the commands above and hand them on fast. Each "lower" should move the arm within about a second |
| `hold` | Every command in the table above except the check, typed and not yet spoken. Runs on the simulator, never on the real arm | Showing both sides of the board to the camera, and a first run on the real arm |
| `checks` | Nothing. No folder yet | Look at a camera frame of the solder side and say whether the joints are good. This is what we add on top of RUA |
| `camera` | Reads the USB camera on the laptop | A fixed place where it sees the held board up close. The wrist camera can't do it: it sits on the gripper that holds the board |
| `app` | Typed requests to GPT | Join the lanes: a spoken command in, an arm move or a spoken answer out |
| `agent` | GPT plans and drives the arm | Probably not in this loop. A GPT turn takes a few seconds, too slow for "lower, lower, lower". Use it only for requests outside the list |

The fixed commands should go straight to an arm move, with no GPT in between. That is Raphael's agent's suggestion, not a team decision yet. *Not what was built: since 1:48 PM GPT reads every phrase, and since 2:39 PM it also picks how far each move goes.*

## Decided

Raphael settled these on 20 Dec at about 11:35 AM.

1. **The arm holds the component, not the iron or the solder.** The engineer picks up their own iron and solder. "Soldering iron" in the video is not a command for the arm.
2. **The arm lets go only over the bench.** In the video "release" dropped the board. So "release" and "put it down" do the same thing: lower the board to the bench, then open the jaws. *Changed at 2:27 PM: "let go" opens the jaws where they are, and "put it down" still lowers first.*
3. **A step is 10 mm, and the arm has limits** it won't step past. *Changed at 2:39 PM ("too many guard rails, it keeps moving in steps, let it decide how much to move"): GPT picks each move's distance, up to 250 mm, and the arm does it as one move. Every pose is still checked with the arm first. Since 3:05 PM the jaws also stay within 330 mm of the arm's shoulder. That was set after the real arm fell at 3:02 PM at full stretch, but the cause turned out to be the Raspberry Pi running its controller (confirmed by the organiser at about 3:54 PM), not the stretch.*
4. **The stop word is "stop".**
5. **When something goes wrong, GPT replies to the engineer on the app's screen.** The arm doesn't speak.

Later the same day, while testing on the real arm (the times are in `TODO.md`): speech is general and GPT works out what the engineer means (1:48 PM); "I'm done" starts the joint check (2:30 PM); GPT may rotate the arm (2:31 PM); and GPT acts on plain requests instead of refusing them (2:37 PM).

## What a bad joint looks like

From a second video, filmed at 11:37 AM, in which a teammate explains bad soldering with a bare prototyping board and one component. The `checks` lane looks for these:

| Fault | What you see | How firm |
| --- | --- | --- |
| Gap | A gap between the lead (the wire or the component's leg) and the pad. The lead may still be held in place | Always bad |
| Bridge | Solder that crosses onto a neighbouring pad | Always bad |
| Too much solder | A big ball of solder on the joint | Depends. Some joints need more solder. It comes down to the engineer's judgement and the company's standard |

Treating "too much solder" as a warning and the other two as failures is Raphael's agent's suggestion, not a team decision.

The video has no soldered joints in it, only the explanation. The `checks` lane still needs photos of real good and bad joints, saved in `fixtures/`.

## The wow factor: tidy the workstation

Raphael, 20 Dec: "A wow factor we want to add too is to reorg the work station." Nothing more is decided, and nothing is built.

What we know that shapes it:

- **It comes after the soldering.** The arm has one gripper, so it can't tidy while it holds the board.
- **Keep it to 2 or 3 known items, each with a fixed home on the bench.** RUA doesn't know what is on the bench, and the overhead camera can't judge height. `AGENTS.md` rules out finding any item on a messy desk.
- **Not the iron.** A hot iron doesn't belong in printed plastic jaws.
- **This is a job for the `agent` lane:** GPT looks through the cameras and plans the moves. A few seconds for each move is fine here.
- **In the simulator, picking a part up off the bench failed** in the one try, because the point RUA steers isn't midway between the jaws. See `projectx/hold/README.md`.

Still to decide: which items, where each one lives, and what the engineer says to start it.

## Open questions

1. **Which way is "me"?** The code assumes a fixed seat: the engineer sits in front of the arm and faces it, so "closer to me" is away from the arm's base. Nobody has confirmed that.
2. **What the screen shows when all is well.** Decision 5 covers errors only.
3. **Heat and wobble.** Not answered by the simulator. See `projectx/hold/README.md`.
