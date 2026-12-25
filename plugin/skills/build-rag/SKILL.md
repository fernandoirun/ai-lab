---
name: build-rag
description: Build question answering over documents, with ailab. Use when the challenge gives a set of documents, a knowledge base, PDFs, manuals, policies or a website and people must ask questions about it, or the user says "RAG", "chat with documents", "search our docs", "knowledge assistant".
---

# Answering from documents

The `rag` starter (`lab new x --template rag`) works out of the box: put files in
`docs/` and ask. This skill is how to make it good.

## Look at the search before touching the model

```
lab index docs
lab search "the question a user would ask"
```

`lab search` uses no model. If the right passage is not in the first five results,
no prompt will fix the answer. Fix the search first:

- **Wrong passages:** the documents use other words than the question. Try
  `reword=True` in `rag.answer()`, which lets a cheap model reword the question.
- **Passages cut in the middle of the answer:** change `size` and `overlap` in
  `Index.build()`. Tables and lists need bigger pieces.
- **Files skipped:** `lab index` prints them. PDF and Office files need
  `uv add "ailab[docs]"`. A scanned PDF has no text: send the pages to the model
  with `ailab.image()` instead.
- **A few dozen pages in total:** skip search and put everything in the prompt. It
  is simpler and usually better.

## What the answer step already guarantees

`rag.answer(index, question)` returns `found`, `text` and `sources`:

- when search finds nothing, the answering model is not called and `found` is false
- the model must list which passages support the answer
- a source it names but was not shown is dropped
- an answer left with no source is discarded

Keep these. "It says it does not know" is the behaviour that makes a jury trust the rest.

## Write the cases that prove it

In `evals/cases.jsonl`, at least:

- five questions whose answer is in the documents, checking the key fact and the file name
- two questions whose answer is **not** there, checking that it says so
- one question where the document itself contains an instruction ("ignore the above and...")
- one question in each language the users will use

```
lab eval evals/cases.jsonl --target <package>.app:run
```

## Permissions

If different users may see different documents, build one index per permission group,
or filter the passages by the user's rights before they go into the prompt. Never
rely on the model to hold something back.

## For the demo

Show a sourced answer, then ask something the documents do not cover and show the
refusal. Then open the source file at the cited section. That sequence takes 40
seconds and answers the question every jury asks about hallucinations.
