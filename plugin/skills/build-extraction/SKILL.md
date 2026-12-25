---
name: build-extraction
description: Turn documents, emails, forms, images or free text into structured data, with ailab. Use when the challenge is about invoices, receipts, contracts, CVs, forms, tickets, medical or legal documents, classification or tagging, or the user says "extract", "parse", "classify", "fill this form from", "structured output".
---

# From documents to data

The `extract` starter (`lab new x --template extract`) reads invoices and flags the
ones whose numbers do not add up. The same three steps work for any document.

## 1. The schema is the contract

Write the JSON Schema first, with the user, from two or three real documents.

- Use `enum` for anything with a fixed list of values.
- Use `pattern` for dates and codes. `ask(..., schema=...)` checks the reply against
  the full schema, and sends the model its own mistakes once before giving up.
- Make a field required only if every document has it. For the rest, allow `null`
  with `"type": ["string", "null"]`, so the model is not pushed to invent a value.

```python
data = ask(wrap(text, "invoice"), system=SYSTEM, schema=SCHEMA).data
```

For a PDF or a photo: `ask("Extract the invoice", attach=[pdf(path)], schema=SCHEMA)`.

## 2. Tell the model to copy, not to correct

In the system prompt: copy values as printed, do not fix sums or fill gaps. A model
that "helpfully" corrects a wrong total hides exactly the document a person needs to see.

## 3. Let code decide what a person reviews

After the model, plain Python checks what can be checked: totals add up, dates are
in range, the tax id has the right length, the customer exists in the database. Each
failed check becomes a reason in a `needs_review` list. Nothing is corrected silently.

This is the part to show in the demo: one clean document that goes straight through,
and one with a wrong total that stops with the reason on screen.

## Measure field by field

```
{"id": "invoice-1", "input": "samples/invoice-1.txt",
 "expect": {"fields": {"number": "2026-0418", "total": 98.01, "lines.1.amount": 37.0}}}
```

`fields` compares exact values, with dots to reach inside (`lines.1.amount`). Ten
documents with their correct values give a number for the pitch: "97 of 104 fields
right, and the 7 wrong ones were all flagged for review" is a sentence a jury remembers.

## Volume and cost

Use `model="fast"` for simple documents and check the score did not drop. `lab trace`
shows tokens and cost per run, so "what does it cost per document" has a real answer.
