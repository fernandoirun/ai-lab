---
name: pitch
description: Write the pitch, the README summary or the slides for an event project. Use when the user says "pitch", "presentation", "slides", "what do I say", "three minutes", "elevator pitch", "prepare for questions", or when the submission asks for a description of the project.
---

# The pitch

Three minutes is about 400 words. The jury has seen twenty projects today and will
remember one sentence of yours. Decide which one.

## Structure

| Part | Time | What it does |
|---|---|---|
| The person | 0:00 to 0:30 | One real person, what they do today, what it costs. No technology. |
| What it does | 0:30 to 0:45 | One sentence. "It reads X and gives Y." |
| The demo | 0:45 to 2:15 | The script in `DEMO.md`. |
| Why believe it | 2:15 to 2:40 | One measured number and what happens when the model is wrong. |
| What is next | 2:40 to 3:00 | The next week of work, and who would use it first. |

The first thirty seconds decide whether they listen to the rest. Write those
sentences out and say them aloud until they sound like speech.

## Rules for every sentence

- **Concrete beats clever.** "She retypes forty invoices every Friday" beats
  "inefficient manual workflows".
- **Every number has a source.** It comes from `lab eval`, `lab trace` or a command
  in the README. If there is no source, the number is not in the pitch.
- **Say the limit yourself.** "It was tested on ten documents, all in Spanish" said
  by you is honesty. Found by the jury it is a hole.
- **No list of technologies.** They can read the repo. Say what was hard.
- **Say what you built here.** If the kit or earlier code was used, one sentence,
  the same thing `DISCLOSURE.md` says.

Write in the language of the event. Keep the user's own way of speaking: ask them
to tell you the project aloud first, and build from their words.

## Slides

Five at most: the person, the sentence, (demo), the number, what is next. One idea
per slide, almost no text. The demo is not a slide.

## Questions to prepare

Write a two-sentence answer for each, using facts from this project:

1. What happens when the model is wrong?
2. What data leaves the user's machine, and where does it go?
3. What does it cost per use? (`lab trace`)
4. How is this different from asking a chatbot directly?
5. What did you build during the event?
6. What would break first with a thousand users?
7. Who pays for this?

"I do not know yet, this is how I would find out" is a good answer to any of them.

## Check before finishing

Read the pitch as the jury member who is most sceptical of AI demos. Remove every
adjective that a number could replace. Time it aloud: if it runs over, cut a whole
part, not words.
