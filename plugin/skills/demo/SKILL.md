---
name: demo
description: Prepare and rehearse the live demo of an event project. Use in the demo phase, when the user says "prepare the demo", "we present in an hour", "demo script", "what do we show", or when the project works and nobody has run it from start to finish yet.
---

# The demo

Juries score what they saw work. A smaller project that runs cleanly for three
minutes beats a bigger one that needs an apology.

## 1. Script it in DEMO.md

One path, four to six steps. For each: what you do, what they see, what you say.
Cut every step that does not serve a judging criterion in `BRIEF.md`.

Order that works:

1. **The person and the problem** (30 seconds, no screen yet): who suffers this and
   what it costs them today.
2. **The main path working**, with a real-looking input.
3. **The moment that shows judgement**: the app refusing, asking for approval,
   citing its source, or flagging a document. This is what separates it from a wrapper.
4. **One number**, from `lab eval` or `lab trace`, on screen with its command.
5. **What comes next**, one sentence.

## 2. Make it independent of the network

```
lab tape record
```

Run every step of the script once, with the exact inputs you will type. Then:

```
lab tape replay
```

Turn the wifi off and run it again. `LAB_REPLAY_DELAY=0.03` makes replayed answers
appear word by word, so it looks like the live thing because it is the live thing,
recorded.

If someone on the jury wants to type their own question, switch to `lab tape auto`:
recorded steps stay instant, new questions go to the model.

## 3. A screen people can read

- `lab ui --target <package>.app:run` gives a chat page with nothing to build.
- Terminal font at 20 or more. Light theme if the room is bright.
- Close everything else. Turn notifications off. Hide bookmarks and other tabs.
- Have the inputs in a text file to paste, not to type.

## 4. Rehearse from a clean start

New terminal, from the project folder, following `DEMO.md` literally, with a timer.
Then fix what went wrong and do it once more. Two rehearsals is the minimum; the
first one always finds something.

## 5. The backup

Record the screen during the second rehearsal. If the laptop, the projector or the
cable fails, play the video and talk over it. Put screenshots of each step in the
slides as a third line of defence.

## 6. Who does what

One person talks, one person drives. If there is one person, the commands are
pasted, never typed, and the talking stops while pasting.

## What to hand back

`DEMO.md` filled in, the rehearsal time, what broke in rehearsal and how it was
fixed, and where the backup video is.
