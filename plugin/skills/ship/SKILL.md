---
name: ship
description: Prepare and check the final submission of an event project. Use in the last phase, when the user says "submit", "we have to hand it in", "final checks", "make the repo public", "write the README", or when the clock enters the submit phase.
---

# Ship

Nothing new gets built in this phase. Half of the projects that fail at submission
fail on something on this list.

## 1. Freeze

```
uv run pytest -q
lab eval evals/cases.jsonl --target <package>.app:run
git add -A && git commit -m "chore: submission candidate"
```

If something is red and cannot be fixed in ten minutes, go back to the last green
commit. A working earlier version beats a broken later one.

## 2. The README a judge reads in two minutes

In this order, short:

1. One sentence: what it does and for whom.
2. A screenshot or a GIF of it working.
3. How to run it: three commands that work on a clean machine, including the
   offline way (`LAB_PROVIDER=fake` or `lab tape replay`).
4. What was measured: the `lab eval` result with the number of cases.
5. What happens when the model is wrong, when input is hostile, when the service is down.
6. What is not done. Honest and short.
7. What was built at the event and what was brought (link to `DISCLOSURE.md`).

## 3. Disclosure

```
lab disclose --assistant "<which coding assistant, used for what>"
```

It writes `DISCLOSURE.md` from the project's own records: which files came with
the kit, which changed, which were written here, and the model calls the project
made. Read it. Fill in the two sections marked "by hand" (data and assets). If the
event's rules ask for a specific format, copy the facts into theirs.

## 4. Secrets

```
git log -p --all | grep -n -i -E "sk-[a-z0-9]|api[_-]?key *=|secret *=|password *=" | head
git ls-files | grep -i -E "\.env$|credentials|\.pem$"
```

Both should print nothing. If a key shows up in history, revoke the key first;
cleaning the history comes second and is the user's decision.

## 5. Publish and check as a stranger

Pushing and making the repository public are the user's actions. Tell them the
commands and wait. Then check from a private browser window, logged out:

- the repo opens and the README renders, images included
- the demo link or video plays without asking for access
- cloning into a new folder and following the README works

## 6. The form

Fill in the submission form from the README, with the user. Check the team names,
the repo URL and the track. Submit ten minutes early: forms close on the second.

## 7. After submitting

`lab clock next --note "submitted at <time>"`, tag the commit
(`git tag submission && git push --tags`) and run the `leave` skill if the machine
is not yours.
