# Installs the ai-lab kit on a Windows machine. No administrator rights needed.
#
#   irm https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.ps1 | iex
#
# From a copy of the repository (a USB stick, no GitHub access):
#   powershell -ExecutionPolicy Bypass -File install.ps1
#
# Options, as environment variables so they also work with `irm | iex`:
#   AILAB_SOURCE     where to install from (a folder or a git URL). Default: this folder, else GitHub.
#   AILAB_CLAUDE=1   also install Claude Code if it is missing
#   AILAB_NO_PLUGIN=1  do not add the plugin to Claude Code
#   AILAB_NO_PATH=1    do not touch the user's PATH
$ErrorActionPreference = 'Stop'
$repo = 'https://github.com/fernandoirun/ai-lab'

function Say($text) { Write-Host "[lab] $text" }
function Have($name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

# 1. uv: it brings its own Python, so the machine needs neither Python nor admin rights.
if (-not (Have 'uv')) {
    Say 'installing uv (https://docs.astral.sh/uv/)'
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Have 'uv')) { throw 'uv was installed but is not on PATH. Open a new terminal and run this script again.' }
}

# 2. The kit itself.
$source = $env:AILAB_SOURCE
if (-not $source) {
    $here = if ($PSScriptRoot) { $PSScriptRoot } else { '' }
    if ($here -and (Test-Path (Join-Path $here 'pyproject.toml'))) { $source = $here } else { $source = "git+$repo" }
}
if ((-not (Test-Path $source)) -and (-not (Have 'git'))) {
    throw 'git is needed to install from GitHub. Install it (winget install Git.Git) or run this script from a copy of the repository.'
}
Say "installing the lab command from $source"
# A fixed Python: left alone, uv picks the newest one, and libraries take months to support it.
uv tool install --force --quiet --python 3.12 "ailab[claude,docs] @ $source"
if ($LASTEXITCODE -ne 0) { throw 'uv could not install the kit (see the message above).' }

$bin = (uv tool dir --bin).Trim()
if ($env:Path -notlike "*$bin*") { $env:Path = "$bin;$env:Path" }
if (-not $env:AILAB_NO_PATH) { uv tool update-shell --quiet 2>$null | Out-Null }

# 3. Claude Code and the plugin.
if ((-not (Have 'claude')) -and $env:AILAB_CLAUDE) {
    Say 'installing Claude Code'
    Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
if ($env:AILAB_NO_PLUGIN) {
    Say 'skipping the Claude Code plugin'
} elseif (Have 'claude') {
    Say 'adding the plugin to Claude Code'
    lab plugin
    if ($LASTEXITCODE -ne 0) { Say 'the plugin could not be added; run `lab plugin` later to try again' }
} else {
    Say 'Claude Code is not installed. To get it: set AILAB_CLAUDE=1 and run this again. The lab command works without it.'
}
if (-not (Have 'git')) { Say 'warning: git is missing. Install it before the event starts: winget install Git.Git' }

# 4. Check and say what comes next.
Write-Host ''
lab doctor
Write-Host ''
Say 'done. Next:'
Write-Host '  lab new my-event --template agent --time 24h'
Write-Host '  cd my-event; uv sync; claude'
Write-Host '  then, in Claude Code:  /lab:kickoff'
Write-Host ''
Write-Host 'A model provider is the one thing this script cannot set up for you: see .env.example in the new project.'
if (-not $env:AILAB_NO_PATH) { Write-Host 'If `lab` is not found in a new terminal, close it and open another one.' }
