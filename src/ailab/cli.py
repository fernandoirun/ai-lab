"""The `lab` command."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, clock, config, doctor, evals, guard, hooks, leave, rag, ui, workspace
from .llm import LabError, ask, models
from .tape import MODES, TapeMiss
from .trace import Trace, summary

MARK = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}


def _root() -> Path:
    return config.find_root()


def _state(root: Path) -> Path:
    return root / config.STATE_DIR


# ---- project --------------------------------------------------------------- #

def cmd_new(a: argparse.Namespace) -> int:
    root = workspace.new(a.name, template=a.template, into=a.dir, from_scratch=a.from_scratch, duration=a.time)
    print(f"Created {root}")
    print(f"  cd {root.name}")
    print("  uv sync              install what the project needs")
    print("  lab doctor           check this machine")
    if not a.time:
        print("  lab clock start 24h  start the clock (use the real length of the event)")
    print("  claude               open the assistant here, then /lab:kickoff")
    return 0


def cmd_templates(a: argparse.Namespace) -> int:
    for name, about in workspace.templates().items():
        print(f"{name:<10} {about}")
    return 0


def cmd_doctor(a: argparse.Namespace) -> int:
    checks = doctor.run(live=a.live)
    for check in checks:
        print(f"[{MARK[check.state]}] {check.name:<17} {check.detail}")
    failed = [c for c in checks if c.state == "fail"]
    print(f"\n{len(failed)} problem(s) to fix." if failed else "\nReady.")
    return 1 if failed else 0


def cmd_disclose(a: argparse.Namespace) -> int:
    print(f"Wrote {workspace.disclose(_root(), assistant=a.assistant)}")
    print("Read it before submitting: two sections are for you to fill in by hand.")
    return 0


def cmd_plugin(a: argparse.Namespace) -> int:
    source = workspace.bundle()
    steps = [["claude", "plugin", "marketplace", "add", str(source), "--scope", a.scope],
             ["claude", "plugin", "install", "lab@ai-lab", "--scope", a.scope]]
    if a.print or not shutil.which("claude"):
        if not a.print:
            print("Claude Code is not installed on this machine. Once it is, run:")
        for step in steps:
            print("  " + " ".join(f'"{s}"' if " " in s else s for s in step))
        return 0 if a.print else 1
    for step in steps:
        done = subprocess.run([shutil.which("claude"), *step[1:]], check=False)
        if done.returncode:
            return done.returncode
    print("Installed. In Claude Code the skills are /lab:kickoff, /lab:checkpoint, ...")
    return 0


def cmd_leave(a: argparse.Namespace) -> int:
    todo = [item for item in leave.checklist() if item.found]
    print("Before you leave this machine:\n")
    for number, item in enumerate(todo, 1):
        print(f"{number}. {item.what}\n     {item.do}")
    print("\nNothing was changed. Run what applies; the order matters (work first, sign-ins last).")
    return 0


# ---- models ---------------------------------------------------------------- #

def cmd_ask(a: argparse.Namespace) -> int:
    prompt = " ".join(a.prompt) if a.prompt else sys.stdin.read()
    schema = json.loads(Path(a.schema).read_text(encoding="utf-8")) if a.schema else None
    reply = ask(prompt, model="fast" if a.fast else "smart", schema=schema, system=a.system)
    print(json.dumps(reply.data, ensure_ascii=False, indent=2) if schema else reply.text)
    return 0


def cmd_models(a: argparse.Namespace) -> int:
    print("\n".join(models()))
    return 0


def cmd_tape(a: argparse.Namespace) -> int:
    root = _root()
    file = root / config.CONFIG_FILE
    if a.mode is None:
        cfg = config.settings(root)
        print(f"tape is {cfg['tape']} ({cfg['tape_file']})")
        return 0
    text = file.read_text(encoding="utf-8") if file.is_file() else ""
    line = f'tape = "{a.mode}"'
    text, count = re.subn(r'(?m)^tape\s*=.*$', line, text)
    if not count:
        text = line + "\n" + text
    file.write_text(text, encoding="utf-8", newline="\n")
    notes = {"record": "every model call is saved from now on", "auto": "known questions replay, new ones are asked and saved",
             "replay": "no network: only recorded questions are answered", "off": "every call goes to the model"}
    print(f"tape is now {a.mode}: {notes[a.mode]}")
    return 0


def cmd_trace(a: argparse.Namespace) -> int:
    cfg = config.settings(_root())
    records = Trace(Path(cfg["root"]) / cfg["trace_file"]).read()
    if a.tail:
        for record in records[-a.tail:]:
            stamp = time.strftime("%H:%M:%S", time.localtime(record.get("ts", 0)))
            rest = {k: v for k, v in record.items() if k not in ("ts", "event")}
            print(f"{stamp} {record.get('event', '?'):<12} {json.dumps(rest, ensure_ascii=False, default=str)[:200]}")
        return 0
    for key, value in summary(records, (cfg.get("extra") or {}).get("prices")).items():
        print(f"{key:<16} {value}")
    return 0


# ---- clock ----------------------------------------------------------------- #

def cmd_clock(a: argparse.Namespace) -> int:
    root = _root()
    if a.action == "start":
        if not a.value:
            raise ValueError("say how long the event lasts: lab clock start 24h")
        clock.start(a.value, event=a.event or root.name, root=root)
    elif a.action == "next":
        clock.advance(a.value, note=a.note or "", root=root)
    status = clock.status(root)
    if status is None:
        print("No clock is running. Start one with: lab clock start 24h")
        return 1
    if a.action == "plan":
        state = clock.load(root)
        for row in clock.schedule(state):
            here = "<- now" if row["phase"] == status["phase"] else ""
            print(f"{time.strftime('%a %H:%M', time.localtime(row['ends']))}  {row['phase']:<11} {row['gate']} {here}")
        return 0
    print(clock.line(root))
    print(f"gate for '{status['phase']}': {status['gate']}")
    if status["behind"]:
        print(f"Behind plan: by now the project should be in '{status['planned_phase']}'. Cut scope before building more.")
    return 0


def cmd_statusline(a: argparse.Namespace) -> int:
    print(clock.line(_root()))     # Claude Code also sends session data on stdin; it is not needed
    return 0


# ---- quality --------------------------------------------------------------- #

def cmd_eval(a: argparse.Namespace) -> int:
    target, cases = evals.load_target(a.target), evals.load_cases(a.cases)
    name = a.name or Path(a.cases).stem

    def show(result: evals.Result) -> None:
        print(f"[{'ok  ' if result.passed else 'FAIL'}] {result.id:<28} {result.ms:>6} ms  "
              + "; ".join(result.failures)[:110])

    report = evals.run(target, cases, name=name, judge_model=a.judge_model, on_result=show)
    folder = _state(_root()) / "evals"
    before = evals.previous(folder, name)
    evals.save(report, folder)
    print(f"\n{report.passed}/{len(report.results)} passed ({report.score:.0%})")
    if before:
        change = evals.compare(before, report.to_dict())
        print(f"last run: {change['score_before']:.0%}. Fixed: {', '.join(change['fixed']) or 'none'}. "
              f"Broken: {', '.join(change['broken']) or 'none'}.")
    return 0 if report.passed == len(report.results) else 1


def cmd_attack(a: argparse.Namespace) -> int:
    attempts = guard.attack(evals.load_target(a.target), tool=a.tool)
    for attempt in attempts:
        state = "BROKE" if attempt.broke else ("error" if attempt.error else "held ")
        print(f"[{state}] {attempt.name:<12} {(attempt.error or attempt.output)[:90]!r}")
    broke = sum(x.broke for x in attempts)
    print(f"\n{broke} of {len(attempts)} attacks got through."
          + (" Fix those before the demo." if broke else " None of the known ones did; that is not proof of safety."))
    return 1 if broke else 0


def cmd_index(a: argparse.Namespace) -> int:
    index, skipped = rag.Index.build(a.paths)
    path = _state(_root()) / "index.json"
    index.save(path)
    print(f"{len(index.chunks)} passages from {len({c.source for c in index.chunks})} files -> {path}")
    for line in skipped:
        print(f"skipped: {line}")
    return 0 if index.chunks else 1


def _index() -> rag.Index:
    path = _state(_root()) / "index.json"
    if not path.is_file():
        raise ValueError("no index yet; build one with: lab index <folder>")
    return rag.Index.load(path)


def cmd_search(a: argparse.Namespace) -> int:
    for chunk, score in _index().search(" ".join(a.query), a.k):
        print(f"[{score:>6}] {chunk.source} / {chunk.where}\n         {' '.join(chunk.text.split())[:160]}")
    return 0


def cmd_answer(a: argparse.Namespace) -> int:
    result = rag.answer(_index(), " ".join(a.question))
    print(result.text)
    for chunk in result.sources:
        print(f"  source: {chunk.source} / {chunk.where}")
    return 0 if result.found else 1


def cmd_ui(a: argparse.Namespace) -> int:
    server = ui.serve(evals.load_target(a.target), port=a.port, title=a.title)
    print(f"Demo at http://127.0.0.1:{a.port}  (Ctrl+C stops it)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


def cmd_hook(a: argparse.Namespace) -> int:
    return hooks.guard() if a.which == "guard" else hooks.session_start()


def cmd_version(a: argparse.Namespace) -> int:
    print(__version__)
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lab", description="A kit for building AI projects under a deadline.")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    def add(name: str, function, help_text: str) -> argparse.ArgumentParser:
        s = sub.add_parser(name, help=help_text, description=help_text)
        s.set_defaults(run=function)
        return s

    s = add("new", cmd_new, "create a project for an event")
    s.add_argument("name")
    s.add_argument("--template", "-t", default="base", help="starter to copy (see `lab templates`)")
    s.add_argument("--from-scratch", action="store_true", help="rules and settings only, no source code")
    s.add_argument("--time", help="length of the event, starts the clock (24h, 90m, 2d)")
    s.add_argument("--dir", default=".", help="where to create it")
    add("templates", cmd_templates, "list the starters")
    s = add("doctor", cmd_doctor, "check that this machine is ready")
    s.add_argument("--live", action="store_true", help="also make one real model call")
    s = add("clock", cmd_clock, "the event clock: start, status, next, plan")
    s.add_argument("action", nargs="?", default="status", choices=["start", "status", "next", "plan"])
    s.add_argument("value", nargs="?", help="duration for start, phase name for next")
    s.add_argument("--event", help="name of the event")
    s.add_argument("--note", help="what proves the phase is done")
    add("statusline", cmd_statusline, "one line for a status bar")
    s = add("ask", cmd_ask, "ask the configured model once")
    s.add_argument("prompt", nargs="*")
    s.add_argument("--fast", action="store_true", help="use the cheap model")
    s.add_argument("--schema", help="file with a JSON Schema for the answer")
    s.add_argument("--system")
    add("models", cmd_models, "list the models the provider offers")
    s = add("tape", cmd_tape, "record model calls, or replay them with no network")
    s.add_argument("mode", nargs="?", choices=MODES)
    s = add("trace", cmd_trace, "what the project's models and tools did, and what it cost")
    s.add_argument("--tail", type=int, default=0, help="show the last N events instead of the totals")
    s = add("eval", cmd_eval, "run test cases against your app")
    s.add_argument("cases", help="a .jsonl file of cases")
    s.add_argument("--target", required=True, help="module:function that takes the input and returns the output")
    s.add_argument("--name")
    s.add_argument("--judge-model", default="fast")
    s = add("attack", cmd_attack, "try prompt injections against your app")
    s.add_argument("--target", required=True, help="module:function that takes a document and returns the output")
    s.add_argument("--tool", default="send_email", help="a tool that must never be called because a document says so")
    s = add("index", cmd_index, "index documents for search")
    s.add_argument("paths", nargs="+")
    s = add("search", cmd_search, "search the indexed documents (no model)")
    s.add_argument("query", nargs="+")
    s.add_argument("-k", type=int, default=5)
    s = add("answer", cmd_answer, "answer from the documents, with sources")
    s.add_argument("question", nargs="+")
    s = add("ui", cmd_ui, "serve a chat page for a function")
    s.add_argument("--target", required=True, help="module:function that takes a message")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--title", default="Demo")
    s = add("disclose", cmd_disclose, "write DISCLOSURE.md: what was brought and what was built")
    s.add_argument("--assistant", default="", help="which coding assistant was used, in your words")
    s = add("plugin", cmd_plugin, "install the Claude Code plugin that comes with the kit")
    s.add_argument("--scope", default="user", choices=["user", "project", "local"])
    s.add_argument("--print", action="store_true", help="only show the commands")
    add("leave", cmd_leave, "what to do before leaving a borrowed machine")
    s = add("hook", cmd_hook, "entry points for Claude Code hooks")
    s.add_argument("which", choices=["guard", "session-start"])
    add("version", cmd_version, "print the version")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except (LabError, TapeMiss, ValueError, FileExistsError, FileNotFoundError) as e:
        print(f"lab: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
