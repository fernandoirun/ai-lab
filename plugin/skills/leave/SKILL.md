---
name: leave
description: Clean up before walking away from a borrowed or shared computer. Use at the end of an event, when the user says "we are done", "I have to return the laptop", "clean up", "log me out", or after the submission is sent on a machine that is not theirs.
---

# Leaving the machine

A borrowed laptop with your GitHub session open is worse than a lost one. Five
minutes, in this order.

## 1. See what is here

```
lab leave
```

It lists what it found on this computer: work that is not pushed, files with keys,
tools that are signed in, a git identity. It changes nothing.

## 2. Get the work out first

Do not log out of anything until the work is safe somewhere else.

- commit everything, push every branch, push the tags
- open the repository in the browser and check the last commit is there
- copy off anything that is not in git and is needed: the demo video, the tape in
  `.lab/tape.jsonl`, the slides

## 3. Take the keys with you

- Delete `.env`. If a key was created only for this event, revoke it in the
  provider's console as well: deleting the file does not disable the key.
- Run the sign-out commands `lab leave` printed. These are the user's actions:
  show the commands and let them run each one.
- In the browser: sign out of GitHub, the model provider's console and mail, and
  clear saved passwords for those sites.

## 4. Remove what was installed, if asked to

`lab leave` prints the uninstall commands for the plugin and for `lab` itself.
Leave shared tools (git, uv, Python) alone unless the organisers ask otherwise.

## 5. Check

Run `lab leave` once more. What remains should be only things the user decided to keep.

If this is the user's own computer, say so and skip steps 3 and 4.
