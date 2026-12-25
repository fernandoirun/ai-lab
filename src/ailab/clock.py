"""The clock of the event: how long is left and what should exist by now.

The plan splits the time into phases with a gate at the end of each. A gate is
something you can show, not something you intend. The split leaves the last
quarter for the demo and the submission, because that is where events are lost.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import config

# (name, share of the total time, what must be true before moving on)
PHASES: list[tuple[str, float, str]] = [
    ("understand", 0.08, "The brief is written in BRIEF.md: who it is for, what will be judged, what is out."),
    ("skeleton", 0.12, "The thinnest end-to-end version runs: input in, something out, even if it is fake."),
    ("build", 0.40, "The one main path works with real input and has at least 5 eval cases passing."),
    ("harden", 0.15, "Evals pass, `lab attack` was run, every external call has a fallback or a recording."),
    ("demo", 0.15, "The demo is scripted in DEMO.md and was rehearsed once from a clean start."),
    ("submit", 0.10, "README, DISCLOSURE.md and the submission form are done. Nothing new gets built."),
]


def _file(root: Path) -> Path:
    return root / config.STATE_DIR / "state.json"


def load(root: Path | None = None) -> dict:
    path = _file(root or config.find_root())
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(state: dict, root: Path | None = None) -> None:
    path = _file(root or config.find_root())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")


def parse_duration(text: str) -> int:
    """Seconds in `24h`, `90m`, `1h30m`, `2d`, or a bare number of hours."""
    text = text.strip().lower()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return int(float(text) * 3600)
    parts = re.findall(r"(\d+(?:\.\d+)?)([dhm])", text)
    if not parts or "".join(a + b for a, b in parts) != text:
        raise ValueError(f"could not read a duration from {text!r} (try 24h, 90m or 1h30m)")
    return int(sum(float(amount) * {"d": 86400, "h": 3600, "m": 60}[unit] for amount, unit in parts))


def start(duration: str, *, event: str = "", root: Path | None = None, now: float | None = None) -> dict:
    """Start (or restart) the clock for an event that lasts `duration` from now."""
    now = now or time.time()
    state = load(root)
    state.update({"event": event or state.get("event", ""), "started": now,
                  "deadline": now + parse_duration(duration), "phase": PHASES[0][0], "checkpoints": []})
    save(state, root)
    return state


def schedule(state: dict) -> list[dict]:
    """Each phase with the moment it should end."""
    total = state["deadline"] - state["started"]
    rows, cursor = [], state["started"]
    for name, share, gate in PHASES:
        cursor += total * share
        rows.append({"phase": name, "ends": cursor, "gate": gate})
    return rows


def status(root: Path | None = None, now: float | None = None) -> dict | None:
    """Where the event stands, or None when no clock is running."""
    state = load(root)
    if "deadline" not in state:
        return None
    now = now or time.time()
    rows = schedule(state)
    names = [row["phase"] for row in rows]
    planned = next((row for row in rows if now < row["ends"]), rows[-1])
    current = state.get("phase", names[0])
    ahead = names.index(current) - names.index(planned["phase"])
    return {
        "event": state.get("event", ""), "left": int(state["deadline"] - now),
        "elapsed_share": round(min(1.0, max(0.0, (now - state["started"]) / (state["deadline"] - state["started"]))), 3),
        "phase": current, "gate": rows[names.index(current)]["gate"],
        "phase_ends_in": int(rows[names.index(current)]["ends"] - now),
        "planned_phase": planned["phase"], "behind": ahead < 0, "over": now >= state["deadline"],
        "checkpoints": state.get("checkpoints", []),
    }


def advance(to: str | None = None, *, note: str = "", root: Path | None = None, now: float | None = None) -> dict:
    """Close the current phase (recording `note` as the evidence) and open the next."""
    state = load(root)
    if "deadline" not in state:
        raise ValueError("no clock is running; start one with `lab clock start 24h`")
    names = [name for name, _, _ in PHASES]
    current = state.get("phase", names[0])
    target = to or names[min(names.index(current) + 1, len(names) - 1)]
    if target not in names:
        raise ValueError(f"unknown phase {target!r}; phases are: {', '.join(names)}")
    state.setdefault("checkpoints", []).append({"phase": current, "at": now or time.time(), "note": note})
    state["phase"] = target
    save(state, root)
    return state


def human(seconds: int) -> str:
    sign, seconds = ("-" if seconds < 0 else ""), abs(int(seconds))
    hours, minutes = seconds // 3600, seconds % 3600 // 60
    return f"{sign}{hours}h{minutes:02d}m" if hours else f"{sign}{minutes}m"


def line(root: Path | None = None, now: float | None = None) -> str:
    """One short line for a status bar."""
    s = status(root, now)
    if s is None:
        return "lab: no clock (lab clock start 24h)"
    if s["over"]:
        return f"lab: time is up ({human(s['left'])})"
    late = " LATE" if s["behind"] else ""
    return f"lab: {human(s['left'])} left | {s['phase']}{late} | next gate in {human(s['phase_ends_in'])}"
