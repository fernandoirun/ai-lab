---
name: stuck
description: Get unstuck fast during an event. Use when the same error has come back twice, when twenty minutes went by without progress, when the user says "it does not work", "I am stuck", "why is this failing", "we are losing time", or when a fix was tried and did not help.
---

# Stuck

At an event the cost of a bug is not the bug, it is the hour that disappears into
it. This skill puts a limit on that hour.

## 1. Stop and state it

Write three lines before touching anything else:

- what I expected to happen
- what happened instead (the exact error, copied, not described)
- the last thing that worked, and what changed since

Half the time the answer is in the third line. `git diff` and `git stash` find it:
stash the changes, confirm the old version works, bring them back one by one.

## 2. Make it small

Reproduce the failure in the smallest thing possible: one function call, one
request, ten lines in a scratch file. For a model problem, `lab ask "..."` with the
exact prompt. For an agent, `lab trace --tail 30` shows each step it really took.

## 3. Two guesses, each with a test

Name two possible causes. For each, the one command that would prove or rule it
out. Run those. Do not change code to "see if it helps" without a guess behind it.

Common causes at events, to check first:

- the key is not loaded: `lab doctor` (it shows which are set, not their values)
- the wrong model name for this provider: `lab models`
- a rate limit or an empty credit balance: read the error body, it says so
- the reply was cut off: `stop` is `max_tokens`, raise `max_tokens`
- the JSON does not fit the schema: the error lists which fields
- replay mode is on and the question is new: `lab tape`
- a path or encoding difference on this machine (Windows paths, UTF-8)

## 4. Set a timer

Fifteen more minutes. When it rings, choose one of these and say which:

- **Go around.** Hardcode it, fake it, use a saved response. A fake step in a
  working demo can be replaced later; a missing demo cannot.
- **Cut it.** Move the feature to "Out of scope" in `BRIEF.md`.
- **Ask.** A mentor or an organiser, with the three lines from step 1. That is what they are there for.

## 5. When it is fixed

Write the cause in one line in the commit message, and add an eval case or a test
if it can come back. Then `lab clock` to see what the detour cost.
