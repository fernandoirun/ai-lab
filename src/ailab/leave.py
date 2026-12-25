"""Before walking away from a machine that is not yours.

`lab leave` looks at what is on this computer and lists what to do, most
important first: get the work off it, then take your sign-ins with you. It only
reports. Logging out and deleting are for the person to run, because this may
just as well be their own laptop.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import config


@dataclass
class Item:
    what: str
    found: bool
    do: str        # the command or action that deals with it


def _out(*command: str, cwd: Path | None = None) -> str:
    if not shutil.which(command[0]):
        return ""
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (done.stdout + done.stderr).strip()


def checklist(root: Path | None = None, home: Path | None = None) -> list[Item]:
    root, home = root or config.find_root(), home or Path.home()
    items: list[Item] = []
    if (root / ".git").exists():
        dirty = _out("git", "status", "--porcelain", cwd=root)
        items.append(Item("Uncommitted work in this project", bool(dirty), "git add -A && git commit -m \"...\""))
        remote = _out("git", "remote", cwd=root)
        items.append(Item("This project has no remote: the work exists only here", not remote,
                          "create the repository and `git push -u origin main`"))
        if remote:
            unpushed = _out("git", "log", "--oneline", "--branches", "--not", "--remotes", cwd=root)
            items.append(Item("Commits that were never pushed", bool(unpushed), "git push"))
    env_files = [p for p in root.glob(".env*") if p.is_file() and p.name != ".env.example"]
    items.append(Item("Files with keys in this project (" + ", ".join(p.name for p in env_files) + ")"
                      if env_files else "Files with keys in this project", bool(env_files),
                      "delete them, and revoke any key that was created just for this event"))
    items.append(Item("Claude Code is signed in on this machine", (home / ".claude" / ".credentials.json").is_file(),
                      "claude auth logout"))
    items.append(Item("The Anthropic CLI is signed in", (home / ".config" / "anthropic").is_dir(), "ant auth logout"))
    gh = _out("gh", "auth", "status")
    items.append(Item("GitHub CLI is signed in", "Logged in" in gh, "gh auth logout"))
    email = _out("git", "config", "--global", "user.email")
    items.append(Item(f"Git is set up with an identity ({email})" if email else "Git has a global identity",
                      bool(email), "git config --global --unset user.name && git config --global --unset user.email"))
    helper = _out("git", "config", "--global", "credential.helper")
    items.append(Item("Git may have stored a password or token", bool(helper),
                      "remove the github.com entry from the system credential manager"))
    items.append(Item("The lab plugin is installed in Claude Code",
                      (home / ".claude" / "plugins").is_dir() and "lab@ai-lab" in _out("claude", "plugin", "list"),
                      "claude plugin uninstall lab@ai-lab && claude plugin marketplace remove ai-lab"))
    items.append(Item("The lab command is installed", bool(shutil.which("lab")), "uv tool uninstall ailab"))
    items.append(Item("Browser sessions (GitHub, the model provider's console, mail)", True,
                      "sign out in the browser and clear its saved passwords; this cannot be checked from here"))
    return items
