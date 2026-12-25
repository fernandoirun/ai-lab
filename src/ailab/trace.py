"""The audit trail: one JSON object per line, for every model call and action.

A judge asks "what did it actually do?" and this file answers. It also adds up
tokens, time and an estimated cost.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

# USD per million tokens (input, output). First-party Claude API list prices,
# read on 2026-12-10. An estimate: override them under [prices] in lab.toml.
PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-6": (4.0, 20.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}

_lock = threading.Lock()


def cost_usd(model: str, usage: dict, prices: dict | None = None) -> float | None:
    """Estimated cost of one call, or None when the model's price is unknown."""
    table = {**PRICES, **{k: tuple(v) for k, v in (prices or {}).items()}}
    if model not in table:
        return None
    price_in, price_out = table[model]
    cached = usage.get("cached_tokens", 0)
    fresh = max(usage.get("input_tokens", 0) - cached, 0)
    total = fresh * price_in + cached * price_in * 0.1 + usage.get("output_tokens", 0) * price_out
    return round(total / 1_000_000, 6)


class Trace:
    """Append-only JSONL log. Safe to share between threads."""

    def __init__(self, path: Path | str | None):
        self.path = Path(path) if path else None

    def log(self, event: str, **fields: Any) -> dict:
        record = {"ts": round(time.time(), 3), "event": event, **fields}
        if self.path:
            line = json.dumps(record, ensure_ascii=False, default=str)
            with _lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        return record

    def read(self) -> list[dict]:
        if not self.path or not self.path.is_file():
            return []
        records = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except ValueError:
                continue  # a half-written last line must not break the summary
        return records


def summary(records: list[dict], prices: dict | None = None) -> dict:
    """Totals for a run: calls, tokens, time, estimated cost, actions and denials."""
    calls = [r for r in records if r.get("event") == "llm"]
    live = [r for r in calls if not r.get("replayed")]
    costs = [cost_usd(r.get("model", ""), r.get("usage", {}), prices) for r in live]
    known = [c for c in costs if c is not None]
    return {
        "llm_calls": len(calls),
        "replayed": len(calls) - len(live),
        "input_tokens": sum(r.get("usage", {}).get("input_tokens", 0) for r in live),
        "output_tokens": sum(r.get("usage", {}).get("output_tokens", 0) for r in live),
        "cached_tokens": sum(r.get("usage", {}).get("cached_tokens", 0) for r in live),
        "llm_seconds": round(sum(r.get("ms", 0) for r in live) / 1000, 1),
        "cost_usd": round(sum(known), 4) if known else None,
        "cost_is_partial": len(known) != len(costs),
        "actions": sum(1 for r in records if r.get("event") == "tool_result"),
        "denied": sum(1 for r in records if r.get("event") == "denied"),
        "errors": sum(1 for r in records if r.get("event") == "error"),
    }
