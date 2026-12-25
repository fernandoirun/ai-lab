"""Record model answers once, replay them forever.

If the AI goes down, the work goes on: a demo recorded on the tape runs with no
network, no key and no rate limit. The same tape makes tests repeatable and stops
you paying twice for the same question while you build.

Modes (LAB_TAPE): off, record (always call, save), replay (never call; a miss is
an error) and auto (replay when known, otherwise call and save).
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

MODES = ("off", "record", "replay", "auto")
_lock = threading.Lock()


class TapeMiss(LookupError):
    """Replay mode was asked for a request that is not on the tape."""


def request_key(request: dict) -> str:
    """Stable fingerprint of what was asked: same question, same key."""
    canonical = json.dumps(request, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


class Tape:
    def __init__(self, path: Path | str, mode: str = "auto"):
        if mode not in MODES:
            raise ValueError(f"tape mode must be one of {MODES}, got {mode!r}")
        self.path, self.mode = Path(path), mode
        self._entries: dict[str, dict] | None = None

    def _load(self) -> dict[str, dict]:
        if self._entries is None:
            self._entries = {}
            if self.path.is_file():
                for line in self.path.read_text(encoding="utf-8").splitlines():
                    try:
                        entry = json.loads(line)
                        self._entries[entry["key"]] = entry["reply"]
                    except (ValueError, KeyError, TypeError):
                        continue
        return self._entries

    def __len__(self) -> int:
        return len(self._load())

    def get(self, request: dict) -> dict | None:
        """The recorded reply, or None. In replay mode a miss raises TapeMiss."""
        if self.mode in ("off", "record"):
            return None
        reply = self._load().get(request_key(request))
        if reply is None and self.mode == "replay":
            asked = _last_user_text(request)
            raise TapeMiss(
                f"not on the tape ({self.path}): {asked[:80]!r}. "
                "Record it first with LAB_TAPE=record, or use LAB_TAPE=auto."
            )
        return reply

    def put(self, request: dict, reply: dict[str, Any]) -> None:
        if self.mode in ("off", "replay"):
            return
        key = request_key(request)
        entry = {"key": key, "asked": _last_user_text(request)[:200], "reply": reply}
        line = json.dumps(entry, ensure_ascii=False, default=str)
        with _lock:
            self._load()[key] = reply
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")


def _last_user_text(request: dict) -> str:
    for message in reversed(request.get("messages", [])):
        if message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, str):
                return content
            return " ".join(p.get("text", "") for p in content or [] if isinstance(p, dict))
    return ""
