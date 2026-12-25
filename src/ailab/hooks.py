"""Hooks for Claude Code, written in Python so they need no bash, jq or node.

`lab hook session-start` tells the assistant where the event stands.
`lab hook guard` stops the few commands that lose work or leak a key.

The guard is deliberately short. It is a seat belt against a slip at 4 a.m.,
not a sandbox: it fails open, so a broken hook can never block the work.
"""
from __future__ import annotations

import json
import re
import sys

from . import clock, config

_REST = r"[^;&|\n]*"                 # the rest of one command: never across `;`, `&&` or a pipe
_SECRET_NAME = r"[A-Za-z_]*(KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Za-z_]*"
_ENV_FILE = r"(^|[\s/\\\"'=])\.env(?!\.example)(\.[\w-]+)*(\s|$|[\"';&|])"
# A whole tree: the root, the home folder, the current folder or everything in it.
_EVERYTHING = r"(/|~|\$HOME|\$\{HOME\}|\$env:USERPROFILE|\.|[A-Za-z]:)?[/\\]?\*?"

# (patterns that must all match, why) for shell commands that are refused.
BLOCKED_COMMANDS: list[tuple[tuple[str, ...], str]] = [
    ((rf"\brm\s+(-[a-zA-Z-]+\s+)*-[a-zA-Z]*[rR][a-zA-Z]*\s+(-[a-zA-Z-]+\s+)*[\"']?{_EVERYTHING}[\"']?(\s|$|[;&|])",
      r"\brm\s+(-\S+\s+)*[\"']?(/|~|\$|\.|\*|[A-Za-z]:)"), "deletes a whole folder tree"),
    ((r"\b(Remove-Item|rmdir|rd|ri)\b", r"\s-(Recurse|r|s)\b",
      r"\s[\"']?(/|~|\$HOME|\$env:USERPROFILE|\.|[A-Za-z]:)[/\\]?\*?[\"']?(\s|$|[;&|])"), "deletes a whole folder tree"),
    ((r"\bgit\s+reset\s+--hard\b",), "throws away uncommitted work; commit or stash first"),
    ((rf"\bgit\s+clean\b{_REST}\s-[a-zA-Z]*f",), "deletes untracked files for good"),
    ((r"\bgit\s+(checkout|restore)\s+(--\s+)?\.(\s|$)",), "throws away every uncommitted change"),
    ((rf"\bgit\s+push\b{_REST}\s(--force(?!-with-lease)\b|-[a-zA-Z]*f\b|\+\w)",),
     "rewrites the shared branch; use --force-with-lease"),
    ((rf"\bgit\s+add\b{_REST}{_ENV_FILE}",), "would put secrets in git"),
    ((rf"\b(cat|type|more|less|head|tail|bat|Get-Content|gc)\b{_REST}{_ENV_FILE}",),
     "prints secrets into the conversation; `lab doctor` shows which keys are set"),
    ((r"(^|[;&|]\s*)(printenv|env|set)\s*(\||>|$)",), "prints every secret into the conversation"),
    ((rf"(^|[;&|]\s*)printenv\s+{_SECRET_NAME}",), "prints a secret into the conversation"),
    ((rf"\b(echo|printf|Write-Host|Write-Output)\b{_REST}\$(\{{|env:)?{_SECRET_NAME}",),
     "prints a secret into the conversation"),
]

# Shapes of real credentials. Refused when written into any file but .env.
SECRET_SHAPES: list[tuple[str, str]] = [
    (r"\bsk-ant-[A-Za-z0-9_-]{20,}", "an Anthropic key"),
    (r"\bsk-(proj-)?(?=[A-Za-z0-9_-]{0,40}\d)(?=[A-Za-z0-9_-]{0,40}[A-Z])[A-Za-z0-9_-]{32,}", "an API key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "an AWS key"),
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}", "a GitHub token"),
    (r"\bAIza[0-9A-Za-z_-]{35}\b", "a Google key"),
    (r"\bhf_[A-Za-z0-9]{30,}", "a Hugging Face token"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "a private key"),
]


def judge(event: dict) -> str | None:
    """The reason to refuse this tool call, or None to let it through."""
    tool, data = event.get("tool_name", ""), event.get("tool_input") or {}
    if tool in ("Bash", "PowerShell"):
        command = str(data.get("command", ""))
        for patterns, why in BLOCKED_COMMANDS:
            if all(re.search(pattern, command, re.IGNORECASE | re.MULTILINE) for pattern in patterns):
                return f"Blocked by the lab guard: this {why}. If it is really what the person wants, they run it themselves."
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = str(data.get("file_path") or data.get("notebook_path") or "")
        name = re.split(r"[\\/]", path)[-1]
        if name == ".env" or name.startswith(".env.") and name != ".env.example":
            return None
        written = " ".join(str(data.get(k, "")) for k in ("content", "new_string", "new_source"))
        written += " ".join(str(e.get("new_string", "")) for e in data.get("edits") or [] if isinstance(e, dict))
        for pattern, what in SECRET_SHAPES:
            if re.search(pattern, written):
                return (f"Blocked by the lab guard: that text contains what looks like {what}. "
                        "Keys go in .env (ignored by git) and are read from the environment.")
    return None


def guard(stream=None) -> int:
    """PreToolUse hook. Exit code 2 refuses the call and shows the reason to the model."""
    try:
        event = json.loads((stream or sys.stdin).read() or "{}")
        reason = judge(event)
    except Exception:   # fail open: a hook that cannot read its input must not stop the work
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


def session_start() -> int:
    """SessionStart hook: where the event stands, as context for the assistant."""
    root = config.find_root()
    if not (root / config.STATE_DIR).is_dir():
        return 0
    status = clock.status(root)
    lines = ["This is an ai-lab event project. Working rules are in AGENTS.md."]
    if status:
        lines.append(clock.line(root).removeprefix("lab: ").capitalize() + ".")
        lines.append(f"Current phase: {status['phase']}. Its gate: {status['gate']}")
        if status["behind"]:
            lines.append(f"The plan says the project should already be in '{status['planned_phase']}'. "
                         "Say so and propose what to cut before building anything else.")
    else:
        lines.append("No clock is running. Ask how long the event lasts and start it with `lab clock start <duration>`.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(lines)}}))
    return 0
