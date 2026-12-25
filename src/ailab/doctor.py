"""Is this machine ready? Run it on arrival, before anything else.

Shows which settings exist, never their values.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import clock, config, workspace
from .llm import LabError, ask, resolve_model, resolve_provider

KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "LAB_API_KEY", "LAB_BASE_URL",
        "LAB_MODEL", "LAB_PROVIDER", "LAB_EMBED_MODEL")


@dataclass
class Check:
    name: str
    state: str      # ok | warn | fail
    detail: str


def _version(command: str, *args: str) -> str | None:
    path = shutil.which(command)
    if not path:
        return None
    try:
        done = subprocess.run([path, *(args or ("--version",))], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return "found, but it did not answer"
    return (done.stdout or done.stderr).strip().splitlines()[0][:80] if (done.stdout or done.stderr).strip() else "found"


def run(live: bool = False, root: Path | None = None) -> list[Check]:
    checks: list[Check] = []

    def add(name: str, state: str, detail: str) -> None:
        checks.append(Check(name, state, detail))

    version = ".".join(map(str, sys.version_info[:3]))
    add("python", "ok" if sys.version_info >= (3, 11) else "fail", version)
    origin = workspace.installed_from()
    add("ailab", "ok", f"{workspace._version()} from {origin.get('git') or origin.get('path') or 'a package index'}")

    for command, needed, hint in (
        ("git", True, "install git: it is the undo button"),
        ("uv", True, "install uv: https://docs.astral.sh/uv/"),
        ("claude", False, "optional: Claude Code, https://claude.com/claude-code"),
        ("node", False, "optional: only for JavaScript front ends"),
    ):
        found = _version(command)
        add(command, "ok" if found else ("fail" if needed else "warn"), found or hint)

    root = root or config.find_root()
    inside = (root / config.STATE_DIR).is_dir()
    add("workspace", "ok" if inside else "warn", str(root) if inside else "not inside a lab project (lab new <name>)")
    cfg = config.settings(root)
    present = [k for k in KEYS if os.environ.get(k)]
    add("settings", "ok" if present else "warn", ", ".join(present) or "no provider settings found")

    provider = ""
    try:
        provider = resolve_provider(cfg)
        add("provider", "ok", f"{provider}, model {resolve_model(cfg, provider, 'smart')}")
    except LabError as e:
        add("provider", "fail", str(e).splitlines()[0])
    if provider == "claude" and importlib.util.find_spec("anthropic") is None:
        add("anthropic sdk", "fail", "missing: uv add 'ailab[claude]'")
    add("document readers", "ok" if importlib.util.find_spec("markitdown") else "warn",
        "installed" if importlib.util.find_spec("markitdown") else "PDF/Word not readable yet: uv add 'ailab[docs]'")

    if inside:
        env_file, ignore = root / ".env", root / ".gitignore"
        ignored = ignore.is_file() and any(ln.strip() in (".env", ".env*", "*.env")
                                           for ln in ignore.read_text(encoding="utf-8").splitlines())
        if env_file.is_file() and not ignored:
            add("secrets", "fail", ".env exists and .gitignore does not ignore it")
        else:
            add("secrets", "ok", ".env is ignored by git" if ignored else "no .env file")
        add("tape", "ok", f"{cfg['tape']} ({cfg['tape_file']})")
        add("clock", "ok" if clock.status(root) else "warn", clock.line(root))

    free = shutil.disk_usage(root).free / 1e9
    add("disk", "ok" if free > 2 else "warn", f"{free:.0f} GB free")

    if live and provider:
        try:
            reply = ask("Reply with the single word OK.", model="fast", max_tokens=2000, tape=False, root=root)
            add("live call", "ok" if reply.text.strip() else "warn", f"{reply.model} answered in {reply.ms} ms")
        except LabError as e:
            add("live call", "fail", f"{e.kind}: {str(e).splitlines()[0][:120]}")
    return checks
