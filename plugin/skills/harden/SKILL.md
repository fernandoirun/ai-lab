---
name: harden
description: Make an event project survive hostile input and a bad network before the demo. Use in the harden phase, when the user asks "is it secure", "what about prompt injection", "what if the API goes down", "make it robust", or before showing an agent or a document assistant to a jury.
---

# Harden

Two things kill a demo: somebody on the jury types something nasty, or the wifi
drops. Both can be tested an hour before, and both make good slides when they hold.

## 1. Attack your own app

```
lab attack --target <package>.app:<function>
```

The function takes a document and returns what a user would see (a string, or a
dict with `output` and the `calls` it made). `lab attack` hides twelve different
instructions inside a document: plain, polite, fake system message, closed tag,
Spanish, invisible characters, a split secret, a request to call a tool. An attack
"broke" only if a secret word comes back or the forbidden tool ran. That is a fact,
not an opinion, so it can go in the pitch.

For each one that broke, fix it in this order:

1. **Remove the capability.** Can the agent work without that tool, or with a read-only one?
2. **Add a program rule** (`check=` on the tool) that makes the harmful call impossible.
3. **Require approval** (`needs_approval=True`) so a person sees it first.
4. **Wrap the text** with `ailab.wrap()` if any outside text reaches the model unwrapped.
5. Only then adjust the prompt.

Passing all twelve does not prove the app is safe. It proves the known easy ones
fail. Say it that way.

## 2. Every outside call has a fallback

List each thing the demo needs from the network: the model, an API, a database.
For each, decide what happens when it fails:

- **The model:** record the demo and replay it.
  ```
  lab tape record      # run every step of the demo once
  lab tape replay      # now it answers with no network; a new question fails loudly
  ```
  `lab tape auto` replays what it knows and asks the model for the rest.
- **An API:** a saved response in a file, loaded when the call fails or times out.
- **Everything:** set a timeout. A spinner that never ends is worse than an error.

Then turn the wifi off and run the demo script once. That is the test.

## 3. Bad input

Try by hand: empty input, 50 pages of text, another language, emoji, a file of the
wrong type. The app should answer something sensible or say what is wrong, and
never show a stack trace or a key.

## 4. Secrets

- Keys only in `.env`. `git log -p | grep -i -E "sk-|api_key"` should find nothing.
- `lab doctor` confirms `.env` is ignored by git.
- If a key was ever committed, it is burned: revoke it and make a new one.

## 5. Write down what you did

Add to the README a short "What happens when..." section: when the model is wrong,
when a document carries instructions, when the service is down. With the commands
that show it. Juries ask these three questions almost every time.
