#!/usr/bin/env bash
# Installs the ai-lab kit on macOS, Linux or WSL. No sudo.
#
#   curl -fsSL https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.sh | bash
#
# From a copy of the repository (a USB stick, no GitHub access):
#   bash install.sh
#
# Options, as environment variables:
#   AILAB_SOURCE       where to install from (a folder or a git URL). Default: this folder, else GitHub.
#   AILAB_CLAUDE=1     also install Claude Code if it is missing
#   AILAB_NO_PLUGIN=1  do not add the plugin to Claude Code
#   AILAB_NO_PATH=1    do not touch the shell's start-up files
set -eu

repo="https://github.com/fernandoirun/ai-lab"
say() { printf '[lab] %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }

# 1. uv: it brings its own Python, so the machine needs neither Python nor sudo.
if ! have uv; then
  say "installing uv (https://docs.astral.sh/uv/)"
  if have curl; then curl -LsSf https://astral.sh/uv/install.sh | sh
  elif have wget; then wget -qO- https://astral.sh/uv/install.sh | sh
  else echo "curl or wget is needed to download uv" >&2; exit 1; fi
  PATH="$HOME/.local/bin:$PATH"; export PATH
  have uv || { echo "uv was installed but is not on PATH. Open a new terminal and run this again." >&2; exit 1; }
fi

# 2. The kit itself.
source_="${AILAB_SOURCE:-}"
if [ -z "$source_" ]; then
  here=""
  script="${BASH_SOURCE[0]:-}"            # empty when the script arrives through a pipe
  if [ -n "$script" ] && [ -f "$script" ]; then
    here="$(cd "$(dirname "$script")" && { pwd -W 2>/dev/null || pwd; })"   # -W: Git Bash on Windows
  fi
  if [ -n "$here" ] && [ -f "$here/pyproject.toml" ]; then source_="$here"; else source_="git+$repo"; fi
fi
if [ ! -e "$source_" ] && ! have git; then
  echo "git is needed to install from GitHub. Install it, or run this script from a copy of the repository." >&2
  exit 1
fi
say "installing the lab command from $source_"
# A fixed Python: left alone, uv picks the newest one, and libraries take months to support it.
uv tool install --force --quiet --python 3.12 "ailab[claude,docs] @ $source_"

bin="$(uv tool dir --bin)"
lab() { "$bin/lab" "$@"; }          # by full path: this shell's PATH may not have it yet
lab version >/dev/null || { echo "the lab command was installed in $bin but does not run" >&2; exit 1; }
[ -n "${AILAB_NO_PATH:-}" ] || uv tool update-shell --quiet >/dev/null 2>&1 || true

# 3. Claude Code and the plugin.
if ! have claude && [ -n "${AILAB_CLAUDE:-}" ]; then
  say "installing Claude Code"
  curl -fsSL https://claude.ai/install.sh | bash
  PATH="$HOME/.local/bin:$PATH"; export PATH
fi
if [ -n "${AILAB_NO_PLUGIN:-}" ]; then
  say "skipping the Claude Code plugin"
elif have claude; then
  say "adding the plugin to Claude Code"
  lab plugin || say "the plugin could not be added; run 'lab plugin' later to try again"
else
  say "Claude Code is not installed. To get it: AILAB_CLAUDE=1 and run this again. The lab command works without it."
fi
have git || say "warning: git is missing. Install it before the event starts."

# 4. Check and say what comes next.
echo
lab doctor || true
echo
say "done. Next:"
echo "  lab new my-event --template agent --time 24h"
echo "  cd my-event && uv sync && claude"
echo "  then, in Claude Code:  /lab:kickoff"
echo
echo "A model provider is the one thing this script cannot set up for you: see .env.example in the new project."
[ -n "${AILAB_NO_PATH:-}" ] || echo "If 'lab' is not found in a new terminal, close it and open another one."
