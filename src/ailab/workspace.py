"""Start a project for an event, and say honestly afterwards what was brought.

`new()` copies a starter and writes down the fingerprint of every file it
copied. `disclose()` uses that list at the end to separate three things: what
came with the kit, what was changed at the event and what was written there.
Most events ask for exactly that, and the ones that do not still appreciate it.
"""
from __future__ import annotations

import hashlib
import json
import keyword
import re
import shutil
import subprocess
import sys
import time
import tomllib
from importlib import metadata
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import clock, config
from .trace import Trace, summary

SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".lab", "dist", "build"}
REPO = "https://github.com/fernandoirun/ai-lab"


def bundle() -> Path:
    """Folder holding `templates/` and `plugin/`: inside the installed package, or
    the repository itself when running from a checkout."""
    packaged = Path(__file__).parent / "_bundle"
    return packaged if (packaged / "templates").is_dir() else Path(__file__).resolve().parents[2]


def templates() -> dict[str, str]:
    """Starter name -> its one-line description."""
    found = {}
    for folder in sorted((bundle() / "templates").iterdir()):
        if folder.is_dir() and not folder.name.startswith("_"):
            readme = folder / "README.md"
            lines = readme.read_text(encoding="utf-8").splitlines() if readme.is_file() else []
            found[folder.name] = next((ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")), "")
    return found


def installed_from() -> dict:
    """Where this copy of ailab was installed from (PEP 610), so a new project can
    depend on the very same code: {} when it came from a package index."""
    try:
        raw = metadata.distribution("ailab").read_text("direct_url.json")
        info = json.loads(raw) if raw else {}
    except (metadata.PackageNotFoundError, ValueError):
        return {}
    if "vcs_info" in info:
        return {"git": info["url"], "rev": info["vcs_info"].get("commit_id", "")}
    if info.get("url", "").startswith("file:"):
        path = unquote(urlparse(info["url"]).path)             # the URL form escapes spaces as %20
        path = path[1:] if re.match(r"/[A-Za-z]:", path) else path
        return {"path": path, "editable": bool(info.get("dir_info", {}).get("editable"))}
    return {}


def _uv_source() -> str:
    origin = installed_from()
    if origin.get("git"):
        rev = f', rev = "{origin["rev"]}"' if origin.get("rev") else ""
        return f'ailab = {{ git = "{origin["git"]}"{rev} }}'
    if origin.get("path"):
        return f'ailab = {{ path = "{Path(origin["path"]).as_posix()}", editable = true }}'
    return f'ailab = {{ git = "{REPO}" }}'


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def _files(root: Path) -> list[Path]:
    out = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and not SKIP.intersection(path.relative_to(root).parts):
            out.append(path)
    return out


def new(name: str, *, template: str = "base", into: Path | str = ".", from_scratch: bool = False,
        duration: str | None = None, git: bool = True) -> Path:
    """Create the project folder `into/name` and return its path.

    `from_scratch` copies only the working rules and configuration, no source
    code: for events where every line must be written on the day."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", name):
        raise ValueError("the name may use letters, numbers, dots, dashes and underscores")
    available = templates()
    if not from_scratch and template not in available:
        raise ValueError(f"no starter called {template!r}; there are: {', '.join(available)}")
    root = Path(into).resolve() / name
    if root.exists() and any(root.iterdir()):
        raise FileExistsError(f"{root} already exists and is not empty")
    source = bundle() / "templates"
    layers = [source / "_common"] + ([] if from_scratch else [source / template])
    package = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "project"
    if package[0].isdigit():                       # `2026-hack` is a fine folder and not a Python name
        package = "p_" + package
    if keyword.iskeyword(package) or package in sys.stdlib_module_names or package in ("ailab", "tests", "app"):
        package += "_app"                          # would shadow the library, the tests or Python itself
    values = {"{{name}}": name, "{{package}}": package, "{{uv_source}}": _uv_source(),
              "{{template}}": "none" if from_scratch else template}
    for layer in layers:
        for file in _files(layer):
            relative = Path(str(file.relative_to(layer)).replace("__package__", package))
            if relative.name == "gitignore":          # a real .gitignore would hide files inside the kit itself
                relative = relative.with_name(".gitignore")
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                text = file.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                shutil.copyfile(file, target)
                continue
            for key, value in values.items():
                text = text.replace(key, value)
            target.write_text(text, encoding="utf-8", newline="\n")
    state = root / config.STATE_DIR
    state.mkdir(parents=True, exist_ok=True)
    manifest = {
        "kit": "ai-lab", "kit_version": _version(), "kit_source": installed_from() or {"git": REPO},
        "template": values["{{template}}"], "created": time.time(),
        "files": {p.relative_to(root).as_posix(): _digest(p) for p in _files(root)},
    }
    (state / "kit.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if duration:
        clock.start(duration, event=name, root=root)
    if git and shutil.which("git"):
        _git(root, "init", "-q", "-b", "main")
        if _git(root, "config", "user.email").strip():           # never invent an identity on a borrowed machine
            _git(root, "add", "-A")
            _git(root, "commit", "-q", "-m", f"chore: start from the ai-lab kit ({manifest['template']} starter)")
    return root


def _version() -> str:
    try:
        return metadata.version("ailab")
    except metadata.PackageNotFoundError:
        return "0.0.0"


def _git(root: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=30, check=False)
        return done.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def origin_of_files(root: Path) -> dict[str, list[str]]:
    """Every project file sorted into: from the kit and untouched, from the kit
    and changed since, or written after the project was created."""
    try:
        manifest = json.loads((root / config.STATE_DIR / "kit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"files": {}}
    kit = manifest.get("files", {})
    groups: dict[str, list[str]] = {"kit_unchanged": [], "kit_changed": [], "written_here": [], "kit_removed": []}
    present = set()
    for path in _files(root):
        name = path.relative_to(root).as_posix()
        present.add(name)
        if name not in kit:
            groups["written_here"].append(name)
        else:
            groups["kit_unchanged" if kit[name] == _digest(path) else "kit_changed"].append(name)
    groups["kit_removed"] = sorted(set(kit) - present)
    return groups


def disclose(root: Path | None = None, *, assistant: str = "") -> Path:
    """Write DISCLOSURE.md from the kit manifest, the files and the audit trail."""
    root = root or config.find_root()
    try:
        manifest = json.loads((root / config.STATE_DIR / "kit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    groups = origin_of_files(root)
    cfg = config.settings(root)
    usage = summary(Trace(root / cfg["trace_file"]).read(), (cfg.get("extra") or {}).get("prices"))
    models = sorted({r.get("model", "") for r in Trace(root / cfg["trace_file"]).read() if r.get("event") == "llm"} - {""})
    try:
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")).get("project", {})
    except (OSError, ValueError):
        project = {}
    source = manifest.get("kit_source", {})
    if source.get("git"):
        kit_line = "installed from " + source["git"] + (f" at commit `{source['rev'][:12]}`" if source.get("rev") else "")
    else:
        kit_line = f"installed from a local copy (its repository is {REPO})"
    started = time.strftime("%Y-%m-%d %H:%M", time.localtime(manifest["created"])) if manifest.get("created") else "unknown"

    def listing(names: list[str]) -> str:
        return "\n".join(f"- `{n}`" for n in names) if names else "- none"

    cost = "not known for these models" if usage["cost_usd"] is None else f"about ${usage['cost_usd']}"
    text = f"""# Disclosure

What was brought to this event and what was made at it. Generated by `lab disclose`
from the project's own records; the two sections marked *by hand* are written by the team.

## Starting point

- Kit: ai-lab {manifest.get('kit_version', '?')}, {kit_line}
- Starter used: `{manifest.get('template', 'unknown')}`
- Project created: {started}

## Files

Written at the event ({len(groups['written_here'])}):

{listing(groups['written_here'])}

Came with the kit and were changed at the event ({len(groups['kit_changed'])}):

{listing(groups['kit_changed'])}

Came with the kit, unchanged ({len(groups['kit_unchanged'])}):

{listing(groups['kit_unchanged'])}

## AI use

- Coding assistant: {assistant or '_by hand: which assistant and for what_'}
- Model calls made by the project itself, from its audit trail: {usage['llm_calls']} calls
  ({usage['replayed']} replayed from a recording), {usage['input_tokens']} input and {usage['output_tokens']} output tokens, cost {cost}
- Models called: {', '.join(models) or 'none recorded'}

## Third-party code

{listing(sorted(project.get('dependencies', [])))}

## Data and other assets

_By hand: where the data, images and any other material came from, and under what licence._
"""
    path = root / "DISCLOSURE.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path
