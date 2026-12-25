---
name: judge
description: Review an event project the way the jury will, and rank what to fix by points gained per hour. Use before the demo phase, before submitting, after a big change, or when the user asks "would this win", "what is weak", "review the project", "score us".
---

# Judge it before they do

## 1. Get the real criteria

Read the judging criteria and weights in `BRIEF.md`. If they are missing, ask the
user for them or use these four with equal weight and say that you did: does it
work, does it solve a real problem, is it technically sound, is it well presented.

## 2. Send the judge

Start the `judge` agent with the criteria and nothing else about what you think of
the project. It reads the repo, runs what the README says to run, and scores each
criterion with evidence. It does not edit anything.

While it runs, check the three things that lose points regardless of the rubric:

- **The stranger test:** clone the repo into a temp folder and follow the README
  exactly. Does it run? (`git clone . /tmp/fresh && cd /tmp/fresh && ...`)
- **The claims:** every number and every "it can" in the README, the slides and
  `DEMO.md`. Is there a command that shows it? If not, cut the claim or add the proof.
- **The same story everywhere:** README, pitch, demo and `DISCLOSURE.md` use the
  same numbers and describe the same thing.

## 3. Rank the fixes

Put the judge's findings and yours in one table:

| Weakness | Criterion it costs | Points at stake | Time to fix | Do it? |
|---|---|---|---|---|

Sort by points per hour. Draw a line where `lab clock` says the time ends. Fix what
is above the line, top first. What is below goes into the pitch as "next steps",
said openly.

## 4. Fix, then check again

After the fixes, rerun `lab eval` and the demo script once. A fix made in the last
hour that breaks the demo costs more than the weakness it fixed.

## What to hand back

The scorecard, the ranked table with the line drawn, and what was fixed. Do not
soften the scores: the point of doing this now is that it still can be changed.
