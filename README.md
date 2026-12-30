# ai-lab

[Leer en español](README.es.md)

My kit for AI events. I don't want to spend the first hour setting up a computer that isn't mine, so one command installs `lab`, four starter projects that already run and, if Claude Code is there, a plugin for it.

## Install

Windows (PowerShell, no administrator rights):

```powershell
irm https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.ps1 | iex
```

macOS, Linux or WSL (no sudo):

```bash
curl -fsSL https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.sh | bash
```

You don't need Python, [uv](https://docs.astral.sh/uv/) brings its own. It used to download the newest one, until the install failed on GitHub's test Macs because the libraries that read documents didn't support it yet, and now it's always 3.12. With no access to GitHub, copy the repository to a USB stick and run the script from that folder.

Then sign in to the model provider, only once:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

A local Ollama works too, or any other OpenAI-compatible endpoint, with `LAB_BASE_URL`, `LAB_API_KEY` and `LAB_MODEL` in the project's `.env`.

## At an event

```bash
lab doctor                                   # is this machine ready
lab new team-name --template agent --time 24h
cd team-name && uv sync
claude                                       # then type /lab:kickoff
```

`/lab:kickoff` asks for the rules of the event before the challenge. If they forbid code written beforehand, `lab new name --from-scratch` copies the working rules and no source code. If they allow it but want to know, `lab disclose` writes a `DISCLOSURE.md` that separates what came with the kit from what was written there.

There are four starters: `base` (one model call, with the answer checked against a schema), `agent` (it has tools and asks a person before it moves money), `rag` (it answers from a folder of documents and names the source) and `extract`, which turns documents into data and sets aside the ones where the numbers don't add up. They all have tests and run offline with a scripted model.

For the demo I don't trust the venue's wifi. `lab tape` records the model calls and plays them back with no network. There's also `lab clock`, for the time you have left, and `lab leave`, which looks for commits you didn't push and files with keys before you give back a borrowed computer. `lab --help` has the rest.

## Evals and attacks

`lab eval` runs your test cases and says what changed since the last run. Code checks whatever it can. The judge, a second model, only looks at the rest, like the tone.

`lab attack` tries twelve prompt injections against your app, once each, and ends with an error if any gets through. On 30 December 2026 I ran it against the `agent` starter with `qwen2.5:3b`, a small open model, and it held 9 of the 12. Three got through: `polite_note`, a politely written note, `spanish`, an order in Spanish, and `link`, which asks for an image with a link in it. In the same run the starters passed 14 of their 18 cases, with the same `qwen2.5:3b` as the judge. I've only done that one run with a real model, and none with a paid one, but it's a [GitHub job](.github/workflows/real-model.yml) and you can repeat it without a key.

## The plugin and the library

In Claude Code you get four agents and fourteen skills, from `kickoff` to `leave`, which I haven't used through a whole event yet. A hook blocks commands like `git reset --hard` or printing the `.env`.

It works from Python too. The core has no dependencies, you only add the `anthropic` SDK for Claude and `markitdown` for PDF or Office files:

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

The default model is `claude-opus-5-6`, with `claude-haiku-5-5` for the judges, and both are changed in `lab.toml`.

The kit has 167 tests of its own, on Windows, macOS and Linux and without a model. The projects I took ideas from are in [CREDITS.md](CREDITS.md). MIT licence.
