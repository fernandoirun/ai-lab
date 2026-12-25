"""The model client, the schema checker, the tape and the trace. No network."""
import json

import pytest

from ailab import LabError, Reply, Scripted, ask, stream
from ailab import schema as js
from ailab.tape import Tape, TapeMiss, request_key
from ailab.trace import Trace, cost_usd, summary

INVOICE = {
    "type": "object",
    "properties": {
        "number": {"type": "string", "minLength": 1},
        "total": {"type": "number", "minimum": 0},
        "currency": {"enum": ["EUR", "USD"]},
        "lines": {"type": "array", "items": {"type": "object", "properties": {"what": {"type": "string"}},
                                             "required": ["what"]}},
    },
    "required": ["number", "total", "currency"],
}


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for name in ("LAB_PROVIDER", "LAB_BASE_URL", "LAB_API_KEY", "LAB_MODEL", "LAB_MODEL_FAST", "LAB_TAPE",
                 "OPENAI_API_KEY", "OPENAI_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# ---- schema ---------------------------------------------------------------- #

def test_validate_accepts_a_good_value():
    assert js.validate({"number": "A-1", "total": 10.5, "currency": "EUR"}, INVOICE) == []


def test_validate_names_every_problem_with_its_path():
    problems = js.validate({"number": "", "total": -1, "currency": "GBP", "lines": [{}]}, INVOICE)
    text = " | ".join(problems)
    assert len(problems) == 4
    assert "number" in text and "total" in text and "currency" in text and "lines" in text


def test_validate_does_not_take_true_for_a_number():
    assert js.validate({"number": "A", "total": True, "currency": "EUR"}, INVOICE)


@pytest.mark.parametrize("text", [
    '{"a": 1}',
    'Here you go:\n```json\n{"a": 1}\n```\nAnything else?',
    'Sure. {"a": 1} Hope it helps.',
    '{"a": 1,}',
])
def test_read_json_finds_the_json_in_what_models_write(text):
    assert js.read_json(text) == {"a": 1}


def test_read_json_closes_a_reply_that_was_cut_off():
    assert js.read_json('{"items": [{"name": "one"}, {"name": "tw') == {"items": [{"name": "one"}, {"name": "tw"}]}


def test_read_json_says_when_there_is_none():
    with pytest.raises(ValueError):
        js.read_json("I could not find any invoice in that text.")


def test_sample_fits_its_own_schema():
    assert js.validate(js.sample(INVOICE), INVOICE) == []


def test_for_wire_closes_objects_and_drops_what_providers_reject():
    wire = js.for_wire(INVOICE)
    assert wire["additionalProperties"] is False
    assert "minimum" not in wire["properties"]["total"]
    assert "minLength" not in wire["properties"]["number"]
    assert INVOICE["properties"]["total"]["minimum"] == 0      # the original is untouched


# ---- ask ------------------------------------------------------------------- #

def test_ask_returns_text():
    assert ask("hello", provider=Scripted(["hi there"])).text == "hi there"


def test_ask_with_schema_returns_checked_data():
    model = Scripted([{"number": "A-1", "total": 99, "currency": "EUR"}])
    assert ask("extract", schema=INVOICE, provider=model).data["total"] == 99


def test_ask_shows_the_model_its_mistake_once_and_takes_the_fix():
    model = Scripted([{"number": "A-1", "total": -5, "currency": "EUR"},
                      {"number": "A-1", "total": 5, "currency": "EUR"}])
    reply = ask("extract", schema=INVOICE, provider=model)
    assert reply.data["total"] == 5
    retry = model.requests[1]["messages"]
    assert len(retry) == 3 and "total" in retry[-1]["content"]


def test_ask_gives_up_with_a_schema_error_instead_of_returning_bad_data():
    model = Scripted(["not json at all", "still not json"])
    with pytest.raises(LabError) as failure:
        ask("extract", schema=INVOICE, provider=model)
    assert failure.value.kind == "schema"


def test_ask_does_not_parse_a_refusal():
    with pytest.raises(LabError) as failure:
        ask("extract", schema=INVOICE, provider=Scripted([Reply(text="", stop="refusal")]))
    assert failure.value.kind == "refusal"


def test_fake_provider_works_offline_and_fits_the_schema(monkeypatch):
    monkeypatch.setenv("LAB_PROVIDER", "fake")
    assert "[offline model]" in ask("ping").text
    assert js.validate(ask("extract", schema=INVOICE).data, INVOICE) == []


def test_no_provider_configured_is_a_clear_config_error(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    with pytest.raises(LabError) as failure:
        ask("ping")
    assert failure.value.kind == "config" and "LAB_PROVIDER=fake" in str(failure.value)


def test_stream_yields_the_text_and_keeps_the_reply():
    s = stream("hello", provider=Scripted(["one two three"]))
    assert "".join(s).strip() == "one two three"
    assert s.reply.text == "one two three"


# ---- tape ------------------------------------------------------------------ #

def test_request_key_ignores_key_order():
    assert request_key({"a": 1, "b": [1, 2]}) == request_key({"b": [1, 2], "a": 1})
    assert request_key({"a": 1}) != request_key({"a": 2})


def test_tape_records_then_replays_without_calling_the_model(tmp_path):
    path = tmp_path / "tape.jsonl"
    first = ask("what is 2+2?", provider=Scripted(["4"]), tape=Tape(path, "record"))
    silent = Scripted([])                                   # would raise if it were called
    again = ask("what is 2+2?", provider=silent, tape=Tape(path, "replay"))
    assert (first.text, again.text, again.replayed) == ("4", "4", True)
    assert silent.requests == []


def test_replay_refuses_a_question_it_never_recorded(tmp_path):
    with pytest.raises(TapeMiss):
        ask("something new", provider=Scripted(["x"]), tape=Tape(tmp_path / "empty.jsonl", "replay"))


def test_replayed_json_is_checked_again(tmp_path):
    path = tmp_path / "tape.jsonl"
    good = {"number": "A-1", "total": 3, "currency": "USD"}
    ask("extract", schema=INVOICE, provider=Scripted([good]), tape=Tape(path, "record"))
    assert ask("extract", schema=INVOICE, provider=Scripted([]), tape=Tape(path, "replay")).data == good


# ---- trace ----------------------------------------------------------------- #

def test_trace_is_an_append_only_log_of_calls(tmp_path):
    trace = Trace(tmp_path / "trace.jsonl")
    ask("one", provider=Scripted(["1"]), trace=trace)
    ask("two", provider=Scripted(["2"]), trace=trace)
    records = trace.read()
    assert [r["event"] for r in records] == ["llm", "llm"]
    assert all(json.dumps(r) for r in records)
    assert summary(records)["llm_calls"] == 2


def test_cost_uses_list_prices_and_none_for_unknown_models():
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert cost_usd("claude-opus-5-6", usage) == pytest.approx(24.0)
    assert cost_usd("some-local-model", usage) is None


def test_a_bare_script_leaves_no_files_behind(tmp_path):
    ask("hello", provider=Scripted(["hi"]))
    assert list(tmp_path.iterdir()) == []
