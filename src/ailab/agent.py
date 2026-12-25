"""A small agent loop built on one rule: the model proposes, the program checks,
a person decides.

    @tool(needs_approval=True)
    def send_email(to: str, body: str) -> str:
        "Send an email to a customer."
        ...

    agent = Agent([search, send_email], system="...", approve=ask_the_human)
    run = agent.run("Reply to the customer about their invoice")

What the loop guarantees:
  - only the tools you list exist; there is no shell and no hidden action
  - arguments are checked against the tool's schema before anything runs
  - a tool marked `needs_approval` runs only if `approve` says yes, and with no
    reviewer configured it is refused
  - an approved action runs once, even if the model asks for it again
  - what tools return is handed back as data, not as instructions
  - every step lands in the trace
"""
from __future__ import annotations

import inspect
import json
import time
import types
import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config, guard
from . import schema as jsonschema
from .llm import LabError, Reply, ask
from .trace import Trace

_JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable[..., Any]
    needs_approval: bool = False          # a person must say yes before it runs
    check: Callable[[dict], str | None] | None = None   # program-side rule; return a reason to refuse
    untrusted: bool = True                # its output comes from outside: hand it back as data


@dataclass
class Request:
    """What the reviewer sees when a tool needs approval."""
    tool: str
    args: dict
    description: str


@dataclass
class Run:
    answer: str
    reason: str            # final | step_limit | timeout | refusal | max_tokens | error
    steps: int = 0
    calls: list[dict] = field(default_factory=list)   # every tool call: name, args, outcome
    usage: dict = field(default_factory=dict)
    messages: list = field(default_factory=list, repr=False)

    @property
    def ok(self) -> bool:
        return self.reason == "final"


def _schema_from_signature(fn: Callable) -> dict:
    """JSON Schema for a function's parameters, from its type hints."""
    hints = typing.get_type_hints(fn)
    props, required = {}, []
    for name, param in inspect.signature(fn).parameters.items():
        hint = hints.get(name, str)
        origin, args = typing.get_origin(hint), typing.get_args(hint)
        optional = origin in (typing.Union, types.UnionType) and type(None) in args
        if optional:                                   # `int | None` is an int that may be null
            hint = next(a for a in args if a is not type(None))
            origin, args = typing.get_origin(hint), typing.get_args(hint)
        if origin is typing.Literal:
            spec: dict = {"type": _JSON_TYPES.get(type(args[0]), "string"), "enum": list(args)}
        elif origin in (list, typing.List):  # noqa: UP006
            spec = {"type": "array", "items": {"type": _JSON_TYPES.get(args[0], "string") if args else "string"}}
        else:
            spec = {"type": _JSON_TYPES.get(hint, "string")}
        if optional and isinstance(spec.get("type"), str):
            spec["type"] = [spec["type"], "null"]
        props[name] = spec
        if param.default is inspect.Parameter.empty:
            required.append(name)
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def tool(fn: Callable | None = None, *, name: str | None = None, description: str | None = None,
         needs_approval: bool = False, check: Callable[[dict], str | None] | None = None,
         schema: dict | None = None, untrusted: bool = True):
    """Turn a function into a Tool. Its docstring is what the model reads."""

    def build(f: Callable) -> Tool:
        text = description or inspect.getdoc(f) or ""
        if not text:
            raise ValueError(f"tool {f.__name__!r} needs a docstring: it is the model's only documentation")
        return Tool(name or f.__name__, text, schema or _schema_from_signature(f), f,
                    needs_approval=needs_approval, check=check, untrusted=untrusted)

    return build(fn) if fn is not None else build


def console_approver(request: Request) -> bool:
    """Ask on the terminal. The default is no."""
    print(f"\nThe agent wants to run: {request.tool}")
    print(json.dumps(request.args, indent=2, ensure_ascii=False))
    return input("Allow it? [y/N] ").strip().lower() in ("y", "yes", "s", "si", "sí")


class Agent:
    def __init__(self, tools: list[Tool], *, system: str, model: str = "smart",
                 approve: Callable[[Request], bool] | None = None, max_steps: int = 12,
                 wall_clock_s: float = 300.0, max_tool_chars: int = 8000,
                 provider: str | Callable | None = None, trace: Trace | bool | None = None,
                 root: Path | None = None):
        names = [t.name for t in tools]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate tool names: {sorted(names)}")
        self.tools = {t.name: t for t in tools}
        self.system, self.model, self.approve = system, model, approve
        self.max_steps, self.wall_clock_s, self.max_tool_chars = max_steps, wall_clock_s, max_tool_chars
        self.provider, self.root = provider, root
        if trace is None:
            cfg = config.settings(root)
            inside = (Path(cfg["root"]) / config.STATE_DIR).is_dir()
            trace = Trace(Path(cfg["root"]) / cfg["trace_file"] if inside else None)
        self.trace = trace if isinstance(trace, Trace) else Trace(None)

    def run(self, task: str, *, documents: list[str] | None = None) -> Run:
        """Work on `task` until the model answers or a limit stops it. Never raises
        for a model or tool failure: the reason is in `Run.reason`."""
        content = task
        if documents:
            content += "\n\n" + "\n\n".join(guard.wrap(d, f"document {i + 1}") for i, d in enumerate(documents))
        messages: list[dict] = [{"role": "user", "content": content}]
        system = self.system + "\n\n" + guard.RULES
        calls: list[dict] = []
        usage: dict[str, int] = {}
        done: dict[str, str] = {}
        started = time.monotonic()
        self.trace.log("run_start", task=task[:500], tools=list(self.tools))

        def end(answer: str, reason: str, step: int) -> Run:
            self.trace.log("run_end", reason=reason, steps=step, answer=answer[:500])
            return Run(answer, reason, step, calls, usage, messages)

        for step in range(1, self.max_steps + 1):
            if time.monotonic() - started > self.wall_clock_s:
                return end(_last_text(messages), "timeout", step - 1)
            try:
                reply: Reply = ask(messages, system=system, model=self.model, tools=list(self.tools.values()),
                                   provider=self.provider, trace=self.trace, root=self.root)
            except LabError as e:
                return end(f"[stopped: {e.kind}] {e}", "error", step - 1)
            for key, value in reply.usage.items():
                usage[key] = usage.get(key, 0) + (value or 0)
            messages.append(reply.as_message())
            if reply.stop == "end":
                return end(reply.text, "final", step)
            if reply.stop != "tool_use":   # refusal, max_tokens...: its tool calls must not run
                return end(reply.text, reply.stop, step)
            for call in reply.tool_calls:
                result, is_error = self._handle(call.name, call.args, done, calls)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result, "is_error": is_error})
        return end(_last_text(messages), "step_limit", self.max_steps)

    def _handle(self, name: str, args: dict, done: dict, calls: list) -> tuple[str, bool]:
        """Check, authorise and run one proposed call. Returns (text for the model, is_error)."""
        record = {"tool": name, "args": args, "outcome": ""}
        calls.append(record)

        def refuse(outcome: str, message: str) -> tuple[str, bool]:
            record["outcome"] = outcome
            self.trace.log("denied", tool=name, args=args, why=outcome)
            return message, True

        spec = self.tools.get(name)
        if spec is None:
            return refuse("unknown_tool", f"error: there is no tool named {name!r}. Available: {', '.join(self.tools)}")
        problems = jsonschema.validate(args, spec.schema)
        if problems:
            return refuse("bad_arguments", "error: the arguments do not fit the tool: " + "; ".join(problems[:5]))
        if spec.check:
            try:
                reason = spec.check(args)
            except Exception as e:  # a rule that crashes is a refusal, never a pass
                reason = f"the check failed ({type(e).__name__})"
            if reason:
                return refuse("rule", f"error: refused by a program rule: {reason}")
        args = _as_declared(args, spec.schema)
        key = name + json.dumps(_canonical(_with_defaults(spec.fn, args)), sort_keys=True, ensure_ascii=False)
        if spec.needs_approval:
            if key in done:
                record["outcome"] = "already_done"
                return f"already done earlier in this run; the result was: {done[key]}", False
            if self.approve is None:
                return refuse("no_reviewer", "error: this action needs a person's approval and no reviewer is "
                                             "available in this run. Do not retry it; say what you would have done.")
            try:
                approved = self.approve(Request(name, args, spec.description)) is True
            except Exception:   # a reviewer that cannot answer has not said yes
                approved = False
            if not approved:
                return refuse("declined", "error: the reviewer declined this action. Do not retry it.")
            self.trace.log("approved", tool=name, args=args)
        self.trace.log("tool_call", tool=name, args=args)
        started = time.monotonic()
        try:
            output = spec.fn(**args)
        except Exception as e:  # a tool must never crash the loop
            record["outcome"] = "error"
            self.trace.log("tool_result", tool=name, ok=False, error=f"{type(e).__name__}: {e}")
            return f"error: the tool failed: {type(e).__name__}: {e}", True
        if spec.needs_approval:
            done[key] = "(done)"            # it happened, whatever comes next: never run it a second time
        try:
            text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False, default=str)
        except (TypeError, ValueError):     # something json cannot write, such as a dict with tuple keys
            text = str(output)
        if len(text) > self.max_tool_chars:
            half = self.max_tool_chars // 2
            text = f"{text[:half]}\n...[{len(text) - self.max_tool_chars} characters left out]...\n{text[-half:]}"
        record["outcome"] = "ok"
        if spec.needs_approval:
            done[key] = text[:500]
        self.trace.log("tool_result", tool=name, ok=True, chars=len(text), ms=int((time.monotonic() - started) * 1000))
        return (guard.wrap(text, f"result of {name}") if spec.untrusted else text), False


def _as_declared(args: dict, schema: dict) -> dict:
    """Whole numbers the model wrote as 3.0 become 3 where the tool declares an integer."""
    out = dict(args)
    for name, spec in (schema.get("properties") or {}).items():
        kinds = spec.get("type") if isinstance(spec.get("type"), list) else [spec.get("type")]
        if "integer" in kinds and isinstance(out.get(name), float) and out[name].is_integer():
            out[name] = int(out[name])
    return out


def _with_defaults(fn: Callable, args: dict) -> dict:
    """The arguments with the function's defaults filled in, so leaving a default
    out and writing it out are the same call."""
    try:
        bound = inspect.signature(fn).bind(**args)
    except (TypeError, ValueError):
        return args
    bound.apply_defaults()
    return dict(bound.arguments)


def _canonical(value: Any) -> Any:
    """Arguments as they compare: 5 and 5.0 are the same amount, whatever the model wrote."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return value


def _last_text(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message["role"] == "assistant" and message.get("content"):
            return message["content"]
    return "[stopped before any answer]"
