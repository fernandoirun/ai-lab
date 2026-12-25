# {{name}}

One model call that returns checked data: the smallest thing that can be judged.

It reads a message and returns a category, an urgency and a one-line summary. The
answer is checked against a schema before anything uses it. Swap the schema and
the prompt in `src/{{package}}/app.py` for your problem.

```
uv sync
uv run app "The invoice for March was charged twice"     # needs a provider, see .env.example
LAB_PROVIDER=fake uv run app "anything"                  # no network: a canned answer that fits the schema
uv run pytest -q                                         # offline
lab eval evals/cases.jsonl --target {{package}}.app:run
lab ui --target {{package}}.app:run                      # a chat page for the demo
```
