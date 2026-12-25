# {{name}}

Documents turned into data a program can trust, with the doubtful ones set aside.

It reads an invoice and returns its fields. Then plain code checks the sums. An
invoice whose lines do not add up to its total is not corrected by the model: it
is marked for a person to look at. Replace the schema and the checks with yours.

```
uv sync
uv run app samples/invoice-1.txt
uv run pytest -q                                        # offline
lab eval evals/cases.jsonl --target {{package}}.app:run_file
```

For PDF or scanned invoices: `uv add "ailab[docs]"`, or pass the file to the
model directly with `ailab.pdf()` / `ailab.image()`.
