# The use case: the arm is the engineer's third hand

Written on 20 Dec at 11:45 AM. This is the demo we are going for.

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
| "Release" | Opens the jaws |
| "Closer to me" | Moves the board one step towards the engineer |
| "Lower" | Moves the board one step down. Said again, it moves another step |
| "Check for me", "Is it OK?" | Shows both sides of the board to the camera, checks the joints and says the answer |
| "Put it down" | Lowers the board to the bench and lets go |

The video has only "closer" and "lower". "Further" and "higher" are the obvious pair to each, but nobody said them.

## What each lane has to do

| Lane | Has today | Needs for this |
| --- | --- | --- |
| `voice` | Nothing. No folder yet | Hear the commands above and hand them on fast. Each "lower" should move the arm within about a second |
| `hold` | Go to the hold spot, grip, release. Runs on the simulator, never on the real arm | Step moves while it holds the board (closer, lower), putting the board down, and showing both sides to the camera |
| `checks` | Nothing. No folder yet | Look at a camera frame of the solder side and say whether the joints are good. This is what we add on top of RUA |
| `camera` | Reads the USB camera on the laptop | A fixed place where it sees the held board up close. The wrist camera can't do it: it sits on the gripper that holds the board |
| `app` | Typed requests to GPT | Join the lanes: a spoken command in, an arm move or a spoken answer out |
| `agent` | GPT plans and drives the arm | Probably not in this loop. A GPT turn takes a few seconds, too slow for "lower, lower, lower". Use it only for requests outside the list |

The fixed commands should go straight to an arm move, with no GPT in between. That is Raphael's agent's suggestion, not a team decision yet.

## Open questions

1. **"Soldering iron."** In the video the person playing the arm passes the iron with their other hand. We have one arm, and it is holding the board. Either the engineer picks up their own iron, or the arm fetches it before it takes the board. A hot iron in printed plastic jaws is a bad idea, and `AGENTS.md` lists handing items to a person as out of scope.
2. **"Release" dropped the board.** Should the arm let go only when the engineer has hold of the board, or only over the bench, as in "put it down"?
3. **How big is a step?** 10 mm for each "lower" or "closer" is a starting guess. The arm also needs limits, so that it never pushes the board into the bench or the engineer.
4. **A stop word.** One word that freezes the arm at once, in case it mishears.
5. **Which way is "me"?** Simplest is a fixed seat: the engineer always sits in the same place, so "closer to me" is always the same direction.
6. **How the answer is spoken.** An OpenAI speech model, or text on the screen.
7. **Heat and wobble.** Not answered by the simulator. See `projectx/hold/README.md`.
