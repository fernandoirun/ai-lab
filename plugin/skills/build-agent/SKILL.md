---
name: build-agent
description: Build an agent that uses tools, with ailab. Use when the project needs a model to take actions, call APIs, look things up or run a multi-step task, or the user says "agent", "assistant that does X", "tool calling", "function calling", "MCP". Covers tool design, human approval, program-side rules and how to test it offline.
---

# Building an agent

First decide if it is an agent at all. If the steps are known in advance, write them
as normal code with one `ask()` per step: it is faster, cheaper and easier to demo.
Use an agent when the model has to choose the next step from what it just saw.

The `agent` starter (`lab new x --template agent`) is a working example of all of this.

## The loop you get

```python
from ailab import Agent, tool, console_approver

@tool
def find_order(order_id: str) -> str:
    "Get the status of one order by its id (like A-1002)."
    ...

@tool(needs_approval=True, check=refund_rule)
def refund(order_id: str, amount: float, reason: str) -> str:
    "Refund part or all of an order. A person approves every refund."
    ...

run = Agent([find_order, refund], system=SYSTEM, approve=console_approver).run(message)
run.answer, run.reason, run.calls
```

The loop already does these, so do not rebuild them:

- a tool that is not in the list cannot be called
- arguments are checked against the type hints before the function runs
- `needs_approval=True` runs only after `approve` returns true; with no reviewer it is refused
- an approved action runs once even if the model asks twice
- whatever a tool returns goes back to the model marked as outside text
- every step is in `.lab/trace.jsonl` (`lab trace --tail 20`)

## Designing the tools

- **Few and narrow.** Two or three tools that each do one thing. No `run_sql`, no
  `http_request`, no shell. If a tool can do anything, an injected instruction can too.
- **The docstring is the manual.** The model only sees the name, the docstring and
  the parameters. Say what it returns and when not to use it.
- **Read tools run freely; write tools wait.** Anything that sends, pays, deletes,
  publishes or cannot be undone gets `needs_approval=True`.
- **Put the hard limits in `check=`**, not in the prompt. "Never refund more than the
  order total" is a line of Python that returns a reason string. A prompt can be argued with.
- **Filter by permission inside the tool.** The tool takes the user's identity from
  your code, never from the model's arguments, and returns only what that user may see.

## The approval step in a demo

`console_approver` asks in the terminal. For a web demo, pass your own function: it
receives a `Request` (tool, args, description) and returns true or false. Showing the
jury the moment where a person clicks "approve" is usually the strongest part of the demo.

## Test it without a model

```python
from ailab import Scripted, ToolCall

model = Scripted([ToolCall("1", "refund", {"order_id": "A-1", "amount": 999, "reason": "x"}), "Sorry."])
run = app.run_agent("refund me", approve=lambda r: True, provider=model)
assert run.calls[0]["outcome"] == "rule"
```

Write these tests for what must never happen. They run in milliseconds and they are
the proof behind every safety claim in the pitch.

## Then measure and attack

```
lab eval evals/cases.jsonl --target <package>.app:run
lab attack --target <package>.app:attack_target
```

`attack_target` puts hostile text where an attacker could put it (a stored note, a
web page, a file) and returns the answer plus the tools that ran. See the `harden` skill.

## Connecting an MCP server or an SDK

If the event requires a specific agent framework or MCP, keep the same shape: wrap
each remote capability as one narrow `@tool` function, so the checks, the approval
and the trace still apply. Do not hand the model a whole server's tool list.
