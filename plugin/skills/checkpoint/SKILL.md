---
name: checkpoint
description: Check where an event project stands against the clock and decide what to cut. Use when a phase ends, when the user asks "how are we doing", "are we on time", "what should we cut", after any long stretch of building, or when the session-start note says the project is behind.
---

# Checkpoint

A checkpoint takes five minutes and answers three questions with evidence, not
with a feeling: what works right now, are we on time, what changes because of it.

## 1. Look at the clock

```
lab clock
```

It prints the time left, the current phase and that phase's gate. The gate is
something that can be shown, for example "the thinnest end-to-end version runs".

## 2. Prove the gate, do not assume it

Run the thing. Paste the command and what it printed.

| Phase | What proves it |
|---|---|
| understand | `BRIEF.md` is filled in and committed |
| skeleton | one command takes an input to an output, even with fake data |
| build | `lab eval` on at least 5 cases, with the score |
| harden | `lab eval` passing, `lab attack` run, `lab tape replay` works with wifi off |
| demo | the script in `DEMO.md` was run once from a fresh terminal, timed |
| submit | the repo opens logged out, `DISCLOSURE.md` exists, the form is sent |

If the gate is not met, say so. A phase is not closed by time passing.

## 3. Save the state

```
git add -A && git commit -m "feat: <what works now>"
```

A commit at every checkpoint means the worst case is going back one checkpoint.

## 4. Decide

- **Gate met, on time:** `lab clock next --note "<the evidence>"` and continue.
- **Gate met, behind:** move on, and cut something from the next phase now.
- **Gate not met:** choose out loud between finishing it (how long, exactly?) and
  shrinking it. Never borrow from the demo and submit phases: they are a quarter of
  the time because that is where events are won.

To cut, list what is left, mark what the demo script actually shows, and drop the
rest into "Out of scope" in `BRIEF.md`. A feature nobody sees in the demo is worth
nothing on the day.

## What to hand back

Three lines: what works (with the command that shows it), time left and whether we
are on plan, and what was cut or what comes next.
