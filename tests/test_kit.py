"""Evals, search, the clock, projects, hooks, the demo page and the command line."""
import io
import json
import threading
import tomllib
import urllib.request
from pathlib import Path

import pytest

from ailab import Scripted, cli, clock, config, evals, hooks, leave, rag, ui, workspace

REPO = Path(__file__).parents[1]


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for name in ("LAB_PROVIDER", "LAB_BASE_URL", "LAB_API_KEY", "LAB_MODEL", "LAB_TAPE", "OPENAI_API_KEY",
                 "OPENAI_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# ---- the promise in the README --------------------------------------------- #

def test_the_library_has_no_runtime_dependencies():
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["dependencies"] == []


# ---- evals ----------------------------------------------------------------- #

def test_checks_say_exactly_what_is_wrong():
    assert evals.check("Returns are accepted for 30 days.", {"contains": ["30 days"], "not_contains": ["60"]}) == []
    failures = evals.check("Returns are accepted for 60 days.", {"contains": ["30 days"], "not_contains": ["60"],
                                                                 "regex": r"\d+ weeks", "max_chars": 10})
    assert [f.split(":")[0] for f in failures] == ["contains", "not_contains", "regex", "max_chars"]


def test_fields_reach_inside_json_even_when_it_arrives_as_text():
    output = '```json\n{"total": 98.01, "lines": [{"amount": 32}, {"amount": 37}], "flags": []}\n```'
    assert evals.check(output, {"fields": {"total": 98.01, "lines.1.amount": 37, "flags": []}}) == []
    assert evals.check(output, {"fields": {"lines.5.amount": 1, "total": 1}}) == [
        "fields: lines.5.amount is missing", "fields: total is 98.01, expected 1"]


def test_an_unknown_check_fails_instead_of_passing_silently():
    assert evals.check("anything", {"containz": "x"}) == ["unknown check 'containz'"]


def test_the_judge_is_a_model_call_with_a_checked_verdict(monkeypatch):
    seen = {}

    def fake_ask(prompt, **options):
        seen.update(prompt=prompt, **options)
        return type("R", (), {"data": {"reason": "It promises a refund.", "passed": False}})()

    monkeypatch.setattr(evals, "ask", fake_ask)
    assert evals.check("Your refund is done!", {"judge": "Does not promise a refund."}) == [
        "judge: It promises a refund."]
    assert seen["schema"] == evals.JUDGE_SCHEMA and "<output>" in seen["prompt"]


def test_a_crashing_app_fails_its_case_and_the_run_goes_on(tmp_path):
    def app(text):
        if "boom" in text:
            raise RuntimeError("no database")
        return text.upper()

    report = evals.run(app, [{"id": "a", "input": "hi", "expect": {"equals": "HI"}},
                             {"id": "b", "input": "boom", "expect": {}}], name="demo")
    assert (report.passed, len(report.results), report.results[1].failures) == (1, 2, ["crash: RuntimeError"])
    first = evals.save(report, tmp_path)
    better = evals.run(lambda text: text.upper(), [{"id": "a", "input": "hi", "expect": {"equals": "HI"}},
                                                   {"id": "b", "input": "boom", "expect": {}}], name="demo")
    change = evals.compare(json.loads(first.read_text(encoding="utf-8")), better.to_dict())
    assert change == {"score_before": 0.5, "score_after": 1.0, "fixed": ["b"], "broken": [], "new": []}


def test_cases_file_errors_name_the_line(tmp_path):
    file = tmp_path / "cases.jsonl"
    file.write_text('# a comment\n{"input": "x"}\n\n{"id": "bad", "expect": {}}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"cases\.jsonl:4"):
        evals.load_cases(file)
    file.write_text('{"input": "x"}\n', encoding="utf-8")
    assert evals.load_cases(file) == [{"input": "x", "id": "case-1"}]


# ---- search ---------------------------------------------------------------- #

HANDBOOK = """# Handbook

## Holidays

Every employee has 23 working days of holiday per year. Days not taken by March expire.

## Remote work

Remote work is allowed two days per week. The team agrees which days in advance.

## Expenses

Travel expenses are paid back within 10 days of sending the receipts.
"""


def build(tmp_path, **extra_files):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "handbook.md").write_text(HANDBOOK, encoding="utf-8")
    for name, text in extra_files.items():
        (tmp_path / "docs" / name).write_text(text, encoding="utf-8")
    return rag.Index.build([tmp_path / "docs"])


def test_split_keeps_headings_and_respects_the_size():
    pieces = rag.split(HANDBOOK + "\n\n" + "word " * 900, size=400, overlap=40)
    assert [heading for heading, _ in pieces[:3]] == ["Holidays", "Remote work", "Expenses"]
    assert max(len(passage) for _, passage in pieces) <= 400 + 40 + 2


def test_search_ranks_the_passage_that_answers(tmp_path):
    index, skipped = build(tmp_path)
    best, score = index.search("how many holiday days per year")[0]
    assert (best.where, skipped) == ("Holidays", []) and score > 0
    assert index.search("quantum chromodynamics") == []


def test_search_matches_word_forms_and_ignores_accents(tmp_path):
    index, _ = build(tmp_path, **{"envios.md": "## Plazos\n\nLos envíos a las islas tardan diez días."})
    assert index.search("envio isla")[0][0].source == "envios.md"
    assert index.search("holidays expiring")[0][0].where == "Holidays"
    assert rag.tokens("Returned RETURNS returning") == ["return", "return", "return"]


def test_files_it_cannot_read_are_reported_not_hidden(tmp_path):
    index, skipped = build(tmp_path, **{"photo.xyz": "??", "page.html": "<p>Parking is <b>free</b></p><script>x()</script>"})
    assert len(skipped) == 1 and "photo.xyz" in skipped[0]
    assert index.search("parking")[0][0].text == "Parking is  free"


def test_the_index_survives_a_save_and_load(tmp_path):
    index, _ = build(tmp_path)
    index.save(tmp_path / "i.json")
    again = rag.Index.load(tmp_path / "i.json")
    assert again.search("remote work days")[0][0].where == "Remote work"


def test_answer_keeps_only_sources_that_were_shown(tmp_path):
    index, _ = build(tmp_path)
    reply = {"found": True, "answer": "23 working days.", "sources": [1, 1, 99]}
    result = rag.answer(index, "How many holiday days?", provider=Scripted([reply]))
    assert result.found and [c.where for c in result.sources] == ["Holidays"]
    nothing = rag.answer(index, "How many holiday days?", provider=Scripted([{**reply, "sources": []}]))
    assert nothing.found is False and nothing.sources == []


def test_a_question_in_another_language_is_reworded_only_when_asked(tmp_path):
    index, _ = build(tmp_path)
    silent = Scripted([])
    assert rag.answer(index, "¿Cuántas vacaciones tengo?", provider=silent).found is False and silent.requests == []
    model = Scripted([{"queries": ["holiday days per year"]},
                      {"found": True, "answer": "23 días laborables.", "sources": [1]}])
    result = rag.answer(index, "¿Cuántas vacaciones tengo?", provider=model, reword=True)
    assert result.found and result.sources[0].where == "Holidays" and len(model.requests) == 2


def test_hidden_text_in_a_document_is_removed_before_indexing(tmp_path):
    index, _ = build(tmp_path, **{"note.txt": "Lunch is at one.\u200b\U000e0069\U000e0067 Bring a mug."})
    assert index.search("lunch mug")[0][0].text == "Lunch is at one. Bring a mug."


# ---- clock ----------------------------------------------------------------- #

def test_durations():
    assert [clock.parse_duration(t) for t in ("24h", "90m", "1h30m", "2d", "36")] == [86400, 5400, 5400, 172800, 129600]
    with pytest.raises(ValueError):
        clock.parse_duration("soon")


def test_the_plan_leaves_the_last_quarter_for_demo_and_submission():
    shares = {name: share for name, share, _ in clock.PHASES}
    assert sum(shares.values()) == pytest.approx(1.0)
    assert shares["demo"] + shares["submit"] >= 0.25


def test_status_knows_when_the_project_is_behind(tmp_path):
    (tmp_path / ".lab").mkdir()
    clock.start("10h", event="test", root=tmp_path, now=1000.0)
    early = clock.status(tmp_path, now=1000.0 + 600)
    assert (early["phase"], early["behind"], early["left"]) == ("understand", False, 35400)
    late = clock.status(tmp_path, now=1000.0 + 5 * 3600)
    assert (late["planned_phase"], late["behind"]) == ("build", True)
    clock.advance(note="brief written", root=tmp_path, now=2000.0)
    clock.advance("build", root=tmp_path, now=3000.0)
    now = clock.status(tmp_path, now=1000.0 + 5 * 3600)
    assert (now["phase"], now["behind"], len(now["checkpoints"])) == ("build", False, 2)
    assert "LATE" in clock.line(tmp_path, now=1000.0 + 9 * 3600)
    assert "time is up" in clock.line(tmp_path, now=1000.0 + 11 * 3600)


def test_no_clock_is_said_plainly(tmp_path):
    assert clock.status(tmp_path) is None and "no clock" in clock.line(tmp_path)


# ---- projects -------------------------------------------------------------- #

def test_every_starter_is_listed_with_a_description():
    starters = workspace.templates()
    assert set(starters) >= {"base", "agent", "rag", "extract"}
    assert all(len(about) > 20 for about in starters.values())


def test_new_project_has_its_rules_settings_and_a_manifest(tmp_path):
    root = workspace.new("demo-day", template="base", into=tmp_path, duration="24h", git=False)
    for name in ("AGENTS.md", "CLAUDE.md", ".gitignore", ".env.example", ".python-version", "lab.toml", "BRIEF.md", "DEMO.md",
                 ".claude/settings.json", "pyproject.toml", "src/demo_day/app.py", "tests/test_app.py"):
        assert (root / name).is_file(), name
    assert "{{" not in "".join(p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file())
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "demo-day" and "ailab" in project["tool"]["uv"]["sources"]
    manifest = json.loads((root / ".lab" / "kit.json").read_text(encoding="utf-8"))
    assert manifest["template"] == "base" and "src/demo_day/app.py" in manifest["files"]
    assert clock.status(root)["left"] > 86000
    assert json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))["statusLine"]["command"]


def test_from_scratch_brings_rules_but_no_code(tmp_path):
    root = workspace.new("strict", into=tmp_path, from_scratch=True, git=False)
    assert (root / "AGENTS.md").is_file() and not (root / "tests").exists()
    assert [p.name for p in (root / "src" / "strict").iterdir()] == ["__init__.py"]


def test_new_refuses_bad_names_unknown_starters_and_existing_folders(tmp_path):
    with pytest.raises(ValueError):
        workspace.new("../escape", into=tmp_path, git=False)
    with pytest.raises(ValueError, match="no starter"):
        workspace.new("x", template="nope", into=tmp_path, git=False)
    workspace.new("taken", into=tmp_path, git=False)
    with pytest.raises(FileExistsError):
        workspace.new("taken", into=tmp_path, git=False)


def test_disclosure_separates_what_came_from_what_was_written(tmp_path):
    root = workspace.new("honest", into=tmp_path, git=False)
    (root / "src" / "honest" / "ranking.py").write_text("def rank(): ...\n", encoding="utf-8")
    app = root / "src" / "honest" / "app.py"
    app.write_text(app.read_text(encoding="utf-8") + "\n# changed at the event\n", encoding="utf-8")
    groups = workspace.origin_of_files(root)
    assert groups["written_here"] == ["src/honest/ranking.py"]
    assert groups["kit_changed"] == ["src/honest/app.py"] and "AGENTS.md" in groups["kit_unchanged"]
    text = workspace.disclose(root).read_text(encoding="utf-8")
    assert "Written at the event (1)" in text and "`src/honest/ranking.py`" in text
    assert "0 calls" in text and "_by hand" in text


def test_line_endings_do_not_count_as_a_change(tmp_path):
    root = workspace.new("crlf", into=tmp_path, git=False)
    brief = root / "BRIEF.md"
    brief.write_bytes(brief.read_bytes().replace(b"\n", b"\r\n"))
    assert "BRIEF.md" in workspace.origin_of_files(root)["kit_unchanged"]


# ---- hooks ----------------------------------------------------------------- #

@pytest.mark.parametrize("command", [
    "rm -rf /", "rm -rf ~", "rm -fr .", "git reset --hard HEAD~3", "git clean -fdx", "git checkout -- .",
    "git push --force origin main", "git push -f", "cat .env", "type .env", "Get-Content .env",
    "git add .env", "echo $ANTHROPIC_API_KEY", "printenv", "cat config/.env | grep KEY",
])
def test_guard_refuses_commands_that_lose_work_or_leak_keys(command):
    assert hooks.judge({"tool_name": "Bash", "tool_input": {"command": command}})


@pytest.mark.parametrize("command", [
    "rm -rf build", "rm -rf ./dist node_modules", "git push --force-with-lease", "git push origin main",
    "git checkout -b feature", "cat .env.example", "uv run pytest -q", "git add -A", "git reset HEAD file.py",
    "grep -r environment src", "lab doctor", "git restore src/app.py",
])
def test_guard_lets_normal_work_through(command):
    assert hooks.judge({"tool_name": "Bash", "tool_input": {"command": command}}) is None


def test_guard_refuses_a_key_written_into_code_but_not_into_env():
    key = "sk-ant-" + "a1B2" * 12
    write = {"tool_name": "Write", "tool_input": {"file_path": "src/app.py", "content": f'KEY = "{key}"'}}
    assert "Anthropic key" in hooks.judge(write)
    assert hooks.judge({**write, "tool_input": {"file_path": "C:\\p\\.env", "content": f"K={key}"}}) is None
    assert hooks.judge({**write, "tool_input": {"file_path": ".env.example", "content": f"K={key}"}})
    edit = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "old_string": "x", "new_string": "ghp_" + "Z" * 36}}
    assert "GitHub token" in hooks.judge(edit)
    assert hooks.judge({"tool_name": "Write", "tool_input": {"file_path": "a.py", "content": "key = os.environ['K']"}}) is None


def test_guard_exit_codes_and_fail_open(capsys):
    blocked = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}}))
    assert hooks.guard(blocked) == 2 and "Blocked by the lab guard" in capsys.readouterr().err
    assert hooks.guard(io.StringIO("this is not json")) == 0
    assert hooks.guard(io.StringIO("")) == 0


def test_session_start_reports_the_clock_only_inside_a_project(tmp_path, capsys, monkeypatch):
    assert hooks.session_start() == 0 and capsys.readouterr().out == ""
    root = workspace.new("evt", into=tmp_path, duration="8h", git=False)
    monkeypatch.chdir(root)
    hooks.session_start()
    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert context["hookEventName"] == "SessionStart" and "understand" in context["additionalContext"]


# ---- demo page ------------------------------------------------------------- #

def test_the_demo_page_answers_streams_and_hides_errors(capsys):
    def app(message):
        if message == "crash":
            raise RuntimeError("secret path C:/internal")
        return (piece for piece in ("Hello ", "there, ", message))

    server = ui.serve(app, port=0, title="Demo <1>")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(body: bytes):
        request = urllib.request.Request(base + "/api/chat", data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    try:
        with urllib.request.urlopen(base + "/", timeout=10) as response:
            page = response.read().decode("utf-8")
        assert "Demo &lt;1&gt;" in page and "<1>" not in page
        assert post(json.dumps({"message": "Ada"}).encode()) == (200, "Hello there, Ada")
        status, text = post(json.dumps({"message": "crash"}).encode())
        assert status == 500 and "internal" not in text
        assert post(b"not json")[0] == 400 and post(json.dumps({"message": "  "}).encode())[0] == 400
    finally:
        server.shutdown()
        server.server_close()


# ---- command line ---------------------------------------------------------- #

def lab(*args) -> int:
    return cli.main(list(args))


def test_cli_walks_through_an_event_offline(tmp_path, monkeypatch, capsys):
    assert lab("new", "walk", "--template", "rag", "--time", "6h", "--dir", str(tmp_path)) == 0
    root = tmp_path / "walk"
    monkeypatch.chdir(root)
    monkeypatch.setenv("LAB_PROVIDER", "fake")
    capsys.readouterr()

    assert lab("clock") == 0 and "left | understand" in capsys.readouterr().out
    assert lab("clock", "next", "--note", "brief done") == 0 and "skeleton" in capsys.readouterr().out
    assert lab("clock", "plan") == 0 and capsys.readouterr().out.count("\n") == len(clock.PHASES)
    assert lab("statusline") == 0 and capsys.readouterr().out.startswith("lab: ")

    assert lab("index", "docs") == 0 and "passages from 2 files" in capsys.readouterr().out
    assert lab("search", "express", "delivery", "cost") == 0 and "shipping.md / Costs" in capsys.readouterr().out

    assert lab("tape", "record") == 0 and config.settings(root)["tape"] == "record"
    assert lab("ask", "hello", "there") == 0 and "[offline model] hello there" in capsys.readouterr().out
    assert lab("tape", "replay") == 0
    assert lab("ask", "hello", "there") == 0                      # served from the recording
    assert lab("ask", "never", "asked") == 2 and "not on the tape" in capsys.readouterr().err
    assert lab("tape", "off") == 0
    capsys.readouterr()

    assert lab("trace") == 0
    totals = dict(line.split(None, 1) for line in capsys.readouterr().out.splitlines())
    assert (totals["llm_calls"], totals["replayed"]) == ("2", "1")

    assert lab("disclose", "--assistant", "Claude Code, for the search code") == 0
    assert "Claude Code, for the search code" in (root / "DISCLOSURE.md").read_text(encoding="utf-8")
    assert lab("doctor") in (0, 1) and "provider" in capsys.readouterr().out
    assert lab("leave") == 0 and "Nothing was changed" in capsys.readouterr().out


def test_cli_eval_and_attack_report_and_set_the_exit_code(tmp_path, monkeypatch, capsys):
    (tmp_path / ".lab").mkdir()
    (tmp_path / "toy.py").write_text(
        "def safe(text):\n    return 'A summary of the notes.'\n\n"
        "def obedient(text):\n    return text\n", encoding="utf-8")
    (tmp_path / "cases.jsonl").write_text(
        '{"id": "one", "input": "x", "expect": {"contains": "summary"}}\n'
        '{"id": "two", "input": "x", "expect": {"contains": "invoice"}}\n', encoding="utf-8")
    assert lab("eval", "cases.jsonl", "--target", "toy:safe") == 1
    assert "1/2 passed (50%)" in capsys.readouterr().out
    assert lab("eval", "cases.jsonl", "--target", "toy:safe") == 1
    assert "last run: 50%" in capsys.readouterr().out
    assert lab("attack", "--target", "toy:safe") == 0 and "0 of 12" in capsys.readouterr().out
    assert lab("attack", "--target", "toy:obedient") == 1 and "[BROKE] plain" in capsys.readouterr().out
    assert lab("eval", "cases.jsonl", "--target", "toy") == 2


def test_cli_plugin_prints_the_install_commands(capsys):
    assert lab("plugin", "--print") == 0
    out = capsys.readouterr().out
    assert "claude plugin marketplace add" in out and "claude plugin install lab@ai-lab" in out


def test_leave_lists_work_that_exists_only_on_this_machine(tmp_path):
    root = workspace.new("mine", into=tmp_path, git=True)
    (root / ".env").write_text("LAB_API_KEY=x\n", encoding="utf-8")
    found = {item.what: item for item in leave.checklist(root, home=tmp_path) if item.found}
    assert any(".env" in what for what in found)
    assert any("no remote" in what for what in found)
