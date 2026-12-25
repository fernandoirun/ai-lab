---
name: kickoff
description: Start an event project. Use at the beginning of a hackathon, competition or timed challenge, when the user pastes a challenge statement, or says "we just started", "here is the brief", "what do we build". Turns the challenge into a written brief, a clock and one path to build first.
---

# Kickoff

The first half hour decides most events. Teams lose by building the wrong thing well,
or by finding out at the end that the rules did not allow what they did. This skill
spends that half hour on purpose.

## 1. Check the machine (2 minutes)

Run `lab doctor`. Fix every FAIL before anything else. If there is no project yet:

```
lab new <event-name> --template <starter> --time <length of the event>
```

`lab templates` lists the starters. If the rules say all code must be written at the
event, use `--from-scratch`: it brings the working rules and no source code.

## 2. Read the rules before the challenge

Find and write into `BRIEF.md`, in the organisers' own words:

- Is code written before the event allowed? Must it be disclosed?
- Are AI assistants allowed? Must their use be disclosed?
- What exactly is submitted (repo, video, slides, form) and when is the cut-off?
- How is it judged, with what weights, and by whom?

If a rule is unclear, tell the user to ask an organiser now. Do not guess a rule.

## 3. Understand the challenge

Send `scout` agents in parallel, one question each, while you talk to the user:

- the challenge text and the judging criteria: what would a winning entry show?
- each API, dataset or tool the organisers or sponsors provide: does it work right now, what are its limits?
- the data, if any: size, format, quality, what is missing

Then fill the rest of `BRIEF.md` with the user. The hard part is the sentence under
"What we will show working": *A <who> gives it <input> and gets <output>.* One sentence,
one path. Everything else goes under "Out of scope".

## 4. Choose what to build

Propose two or three options and recommend one. For each: what the demo looks like,
which judging criterion it serves, and what can go wrong. Prefer the option where:

- the demo is understandable in 30 seconds by someone who is not technical
- the risky part can be tested in the first hour
- there is something to measure (`lab eval`), because a number beats an adjective

The user chooses. Write the choice into `BRIEF.md`.

## 5. Start the clock and plan

```
lab clock start <duration>     # if `lab new --time` did not start it
lab clock plan                 # the phases with the hour each one must end
```

Read the plan aloud to the user: the hour when the skeleton must run, and the hour
after which nothing new gets built. Then close this phase with what proves it:

```
lab clock next --note "brief written, option chosen: ..."
```

and commit `BRIEF.md`.

## What to hand back

A short message: the one-sentence goal, the option chosen and why, the three hours
that matter (skeleton, feature freeze, submission), and the first thing being built.
