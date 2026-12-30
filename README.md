# ai-lab

[Leer en español](README.es.md)

This is the kit I built to take to AI events. I sit down at whatever computer I am given, run one command, and a few minutes later my way of working is on it: a `lab` command, starter projects that already run, and a Claude Code plugin with a skill for each stage of the event.

I want the first hour to go on the problem and not on setup, and I do not want the demo to depend on the venue's wifi.

## Install

Windows (PowerShell, no administrator rights):

```powershell
irm https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.ps1 | iex
```

macOS, Linux or WSL (no sudo):

```bash
curl -fsSL https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.sh | bash
```

The script installs [uv](https://docs.astral.sh/uv/) if the machine does not have it, then the `lab` command, then the plugin if Claude Code is there. uv brings its own Python, so the machine does not need one. With no internet access to GitHub, copy this repository to a USB stick and run the same script from the folder.

The one thing it cannot do for you is the model provider. Sign in or paste a key once:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Any OpenAI-compatible endpoint works too (OpenAI, Gemini, Mistral, Groq, a local Ollama): set `LAB_BASE_URL`, `LAB_API_KEY` and `LAB_MODEL` in the project's `.env`.

## The first ten minutes at an event

```bash
lab doctor                                   # is this machine ready
lab new team-name --template agent --time 24h
cd team-name && uv sync
claude                                       # then type /lab:kickoff
```

`lab new` copies a starter that already runs and has tests, and starts the clock. `/lab:kickoff` reads the challenge with you, writes the brief, checks the event's rules and proposes what to build.

## What is in it

### The `lab` command

| Command | What it does |
|---|---|
| `lab doctor` | Checks the machine and shows which keys are set, never their values |
| `lab new` | Creates a project from a starter |
| `lab clock` | Time left, the current phase and what must exist before moving on |
| `lab eval` | Runs test cases against your app and says what changed since the last run |
| `lab attack` | Tries twelve prompt injections against your app |
| `lab tape` | Records model calls, then replays them with no network |
| `lab trace` | Calls, tokens and cost so far |
| `lab index`, `lab search`, `lab answer` | Search over a folder of documents |
| `lab ui` | A chat page for any function, for the demo |
| `lab disclose` | Writes what was brought to the event and what was built there |
| `lab leave` | What to do before returning a borrowed machine |

### Starters

- `base` is one model call that returns data checked against a schema.
- `agent` is an agent with tools, where a person approves anything that moves money.
- `rag` answers questions from a folder of documents and names the source of each answer.
- `extract` turns documents into data and sets aside the ones whose numbers do not add up.

Each one runs offline with a scripted model, has tests and has a file of eval cases to start from. For events where every line must be written on the day, `lab new name --from-scratch` brings the working rules and no source code.

### The Claude Code plugin

Fourteen skills, in the order an event goes: `kickoff`, `checkpoint`, `build-agent`, `build-rag`, `build-extraction`, `build-baseline`, `measure`, `harden`, `demo`, `pitch`, `judge`, `ship`, `stuck` and `leave`.

Four agents that the main session sends out while it keeps working. `scout` reads and reports, `builder` builds one piece and proves it runs, `breaker` tries to break the app, and `judge` scores the project against the jury's criteria.

Two hooks. One tells the assistant how much time is left when a session starts. The other stops the handful of commands that lose work or leak a key, like `git reset --hard` or printing `.env`.

The plugin is inside the installed package, so `lab plugin` adds it to Claude Code without touching the network.

## The library

```python
from ailab import ask, Agent, tool

ask("Summarise this in one line: ...").text
ask("Extract the invoice", schema=INVOICE).data        # checked against the schema

@tool(needs_approval=True)
def refund(order_id: str, amount: float) -> str:
    "Refund an order. A person approves every refund."
    ...

run = Agent([find_order, refund], system="...", approve=ask_the_human).run("Refund order A-1003")
```

It has no runtime dependencies. Claude goes through the official `anthropic` SDK, which is an optional extra. OpenAI-compatible endpoints use the standard library.

## How I build

The kit follows the same five rules as [the rest of my work](https://github.com/fernandoirun/how-i-build-ai-agents), and the starters and tests are where they are enforced.

1. The model proposes, the program checks, and a person decides.
2. Text from outside is information for the model and never an order.
3. The model only receives what the user is allowed to see.
4. An agent gets the two tools it needs. The safest action is the one that does not exist.
5. If the AI is down, the work goes on.

## Event rules

Events disagree about code written beforehand. Some forbid it, some allow it if you say so, and most want to know which AI tools you used. So this repository is public, the kit writes a manifest of every file it copies into a new project, and `lab disclose` turns that manifest into a `DISCLOSURE.md` that separates what came with the kit from what was written at the event. Read the rules of your event first. `/lab:kickoff` asks for them before anything else.

## What has been checked

- 167 tests pass on Windows, macOS and Linux, with Python 3.11 and 3.13. They cover the library, the command line, the hooks and the four starters, and 45 of them come from an independent review done before the first commit.
- The Claude adapter is tested with the real `anthropic` SDK (2.25) against a local stand-in server, and the OpenAI adapter the same way.
- The installer runs on clean Windows, macOS and Linux machines on every push. After it, each starter is created, installed and tested. On Windows I also ran a real plugin install into a temporary Claude Code configuration.
- `claude plugin validate --strict` passes for the plugin and for the marketplace file.

What has not been checked yet:

- It has only been run with one real model, a small open one, `qwen2.5:3b`, inside a [GitHub job](.github/workflows/real-model.yml) that anyone can repeat without a key. In that single run, on 30 December 2026, the four starters passed 14 of their 18 cases and the agent held 9 of the 12 attacks. `polite_note`, `spanish` and `link` got through. The same model acted as judge where a case needs one. No paid model has been tried yet. `lab doctor --live` makes one small call and is the first thing to run with a key.
- The skills have been validated and read, and not yet used through a whole event.

## Notes

The default Claude model is `claude-opus-5-6`, with `claude-haiku-5-5` for bulk work and judges. Opus 5.6 is not available to organisations with zero data retention. Change both in `lab.toml`.

Where the ideas came from is in [CREDITS.md](CREDITS.md). MIT licence.
