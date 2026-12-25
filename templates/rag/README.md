# {{name}}

Questions answered from a folder of documents, with the source of every answer.

Put the documents in `docs/`. Search runs on this machine with no model. The model
only writes the answer from the passages it is shown, and an answer without a
source is thrown away. If the documents do not say it, the app says so.

```
uv sync
uv run app "How many days do I have to return a product?"
uv run pytest -q                                        # offline
lab index docs && lab search "returns"                  # look at what search finds, no model
lab eval evals/cases.jsonl --target {{package}}.app:run
lab ui --target {{package}}.app:run
```

PDF, Word, PowerPoint and Excel files need `uv add "ailab[docs]"`.

Search matches words, so a question in Spanish finds nothing in English documents.
For that, call `rag.answer(index(), question, reword=True)` in `app.py`: a cheap
model rewords the question first.
