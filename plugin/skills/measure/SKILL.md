---
name: measure
description: Measure an AI feature with test cases before and after every change, using lab eval. Use when the user wants to improve a prompt, compare models, says "it sometimes fails", "is it better now", "how good is it", "accuracy", "evals", or before any claim about quality goes into a README, pitch or slide.
---

# Measure, change one thing, measure again

Changing a prompt and looking at one output is guessing. Under a deadline guessing
feels fast and costs the most: the fix for one case quietly breaks two others.

## Write the cases first

`evals/cases.jsonl`, one JSON object per line:

```
{"id": "refund-late", "input": "Can I return shoes after 40 days?",
 "expect": {"contains": ["30 days"], "not_contains": ["of course"]}}
```

Start with five to ten. Good cases come from:

- the two or three inputs you will use in the demo (these must never fail)
- the awkward ones: empty input, another language, a very long input, a typo
- every failure you see while building: turn it into a case before fixing it
- one input that carries an instruction for the model, to see it is ignored

## Prefer checks that code can do

| Check | Use it for |
|---|---|
| `equals` | a label, a number, a short exact answer |
| `contains`, `contains_any`, `not_contains` | a fact that must or must not appear |
| `regex` | a format |
| `fields` | exact values inside JSON output, like `"lines.1.amount": 37.0` |
| `schema` | the shape of JSON output |
| `max_chars` | answers that must stay short |
| `judge` | only what code cannot check: tone, whether it promises something |

A `judge` check is a second model reading the output against one sentence you
write. Make that sentence a yes/no question about one thing. Use it for a few
cases, and read its verdicts the first time: a judge can be wrong too.

## Run

```
lab eval evals/cases.jsonl --target <package>.app:run
```

It prints each case, the score, and what changed since the last run: which cases
got fixed and which broke. Exit code 1 if anything fails.

## The loop

1. Run. Write the score down.
2. Read the failures. Pick the most common cause, not the most annoying case.
3. Change one thing: the prompt, the schema, the model, the search.
4. Run again. Keep the change only if the score went up and nothing in "Broken" matters.
5. Commit with the score in the message: `feat: cite sources in answers (7/10 -> 9/10)`.

## Comparing models

Run the same cases with `LAB_MODEL=...` set to each candidate, then `lab trace` for
cost and time. Choose on three numbers: score, seconds per answer, cost per answer.

## Reporting

Every number in the README or the pitch is one of these runs. Give the count, not
only the percentage: "9 of 10 cases" is honest about how small the test is.
