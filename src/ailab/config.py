"""Where settings come from.

Order, strongest first: the real environment, then `.env`, then `lab.toml`,
then defaults. Secrets live only in the environment or in `.env`; `lab.toml` is
safe to commit and holds no keys.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

STATE_DIR = ".lab"
CONFIG_FILE = "lab.toml"

DEFAULTS: dict = {
    "provider": "",            # claude | openai | fake ("" = work it out)
    "base_url": "",            # OpenAI-compatible endpoint
    "effort": "medium",
    "max_tokens": 16000,
    "models": {"smart": "", "fast": ""},
    "tape": "off",             # off | record | replay | auto
    "tape_file": f"{STATE_DIR}/tape.jsonl",
    "trace_file": f"{STATE_DIR}/trace.jsonl",
    "embed_model": "",
    "embed_base_url": "",
}

# Default Claude models. Change them in lab.toml, never in code.
CLAUDE_MODELS = {"smart": "claude-opus-5-6", "fast": "claude-haiku-5-5"}

_ENV = {
    "provider": "LAB_PROVIDER", "base_url": "LAB_BASE_URL", "effort": "LAB_EFFORT",
    "max_tokens": "LAB_MAX_TOKENS", "tape": "LAB_TAPE", "tape_file": "LAB_TAPE_FILE",
    "trace_file": "LAB_TRACE_FILE", "embed_model": "LAB_EMBED_MODEL",
    "embed_base_url": "LAB_EMBED_BASE_URL",
}


def find_root(start: Path | str | None = None) -> Path:
    """Nearest ancestor holding a lab workspace (`.lab/` or `lab.toml`), else `start`."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / STATE_DIR).is_dir() or (folder / CONFIG_FILE).is_file():
            return folder
    return here


def parse_dotenv(text: str) -> dict[str, str]:
    """`KEY=value` lines. Comments, blank lines, `export ` and quotes are handled."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key.replace("_", "").isalnum():
            out[key] = value
    return out


def load_dotenv(root: Path | None = None) -> list[str]:
    """Put `.env` values into the environment without replacing what is already set.

    Returns the names that were loaded (never the values)."""
    path = (root or find_root()) / ".env"
    if not path.is_file():
        return []
    loaded = []
    for key, value in parse_dotenv(path.read_text(encoding="utf-8", errors="replace")).items():
        if key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


def settings(root: Path | None = None) -> dict:
    """The merged, non-secret settings for a workspace."""
    root = root or find_root()
    load_dotenv(root)
    merged = {**DEFAULTS, "models": dict(DEFAULTS["models"])}
    file = root / CONFIG_FILE
    if file.is_file():
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        for key, value in data.items():
            if key == "models" and isinstance(value, dict):
                merged["models"].update({k: str(v) for k, v in value.items()})
            elif key in DEFAULTS:
                merged[key] = value
            else:
                merged.setdefault("extra", {})[key] = value
    for key, env in _ENV.items():
        if os.environ.get(env):
            merged[key] = os.environ[env]
    if os.environ.get("LAB_MODEL"):
        merged["models"]["smart"] = os.environ["LAB_MODEL"]
    if os.environ.get("LAB_MODEL_FAST"):
        merged["models"]["fast"] = os.environ["LAB_MODEL_FAST"]
    merged["max_tokens"] = int(merged["max_tokens"])
    merged["root"] = root
    return merged


def api_key(*names: str) -> str:
    """First non-empty environment variable among `names`."""
    return next((os.environ[n] for n in names if os.environ.get(n)), "")
