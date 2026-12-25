# {{name}}

An agent with tools where a person approves anything that moves money.

It answers questions about orders. It can look an order up by itself. A refund is
only proposed: code checks the amount against the order, and then a person says
yes or no. Replace the tools in `src/{{package}}/app.py` with yours.

```
uv sync
uv run app "Where is order A-1002?"
uv run app "Refund order A-1003, it arrived broken"     # asks you before refunding
uv run pytest -q                                        # offline
lab eval evals/cases.jsonl --target {{package}}.app:run
lab attack --target {{package}}.app:attack_target
lab trace --tail 20                                     # every step the agent took
```
