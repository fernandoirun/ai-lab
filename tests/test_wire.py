"""What actually goes over the wire, checked against a local stand-in server.

The Claude tests use the real `anthropic` SDK pointed at 127.0.0.1, so they check
that the SDK accepts our request and that we read its response objects correctly.
They do not check that the real service accepts the request: only a live call does.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ailab import Agent, LabError, ask, stream, tool

SCHEMA = {"type": "object", "properties": {"city": {"type": "string", "minLength": 1}}, "required": ["city"]}


def claude_message(content, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": content,
            "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 5, "cache_read_input_tokens": 100,
                      "cache_creation_input_tokens": 0}}


def sse(events):
    return "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events).encode()


class Server:
    """Answers each request with the next scripted (status, body, content type)."""

    def __init__(self):
        self.requests, self.script = [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                status, payload, kind = outer.script.pop(0)
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def reply(self, payload, status=200, kind="application/json"):
        self.script.append((status, payload, kind))


@pytest.fixture
def server(monkeypatch, tmp_path):
    for name in ("LAB_PROVIDER", "LAB_BASE_URL", "LAB_API_KEY", "LAB_MODEL", "LAB_MODEL_FAST", "LAB_TAPE",
                 "OPENAI_API_KEY", "OPENAI_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                 "ANTHROPIC_BASE_URL", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    s = Server()
    yield s
    s.http.shutdown()
    s.http.server_close()


@pytest.fixture
def claude(server, monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.setenv("LAB_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return server


@pytest.fixture
def openai(server, monkeypatch):
    monkeypatch.setenv("LAB_BASE_URL", server.url + "/v1")
    monkeypatch.setenv("LAB_API_KEY", "test-key-not-real")
    monkeypatch.setenv("LAB_MODEL", "some-model")
    return server


# ---- Claude, through the official SDK -------------------------------------- #

def test_claude_request_carries_what_the_current_models_need(claude):
    claude.reply(claude_message([{"type": "text", "text": '{"city": "Madrid"}'}]))
    reply = ask("Where is the Prado?", system="Be brief.", schema=SCHEMA, effort="low")
    sent = claude.requests[0]
    body = sent["body"]
    assert reply.data == {"city": "Madrid"} and reply.provider == "claude"
    assert sent["path"].startswith("/v1/messages")
    assert "test-key-not-real" in (sent["headers"].get("x-api-key") or sent["headers"].get("authorization"))
    assert "server-side-fallback-2026-07-01" in sent["headers"]["anthropic-beta"]
    assert body["model"] == "claude-opus-5-6" and body["fallbacks"] == "default"
    assert body["cache_control"] == {"type": "ephemeral"} and body["system"] == "Be brief."
    assert body["output_config"]["effort"] == "low"
    wire_schema = body["output_config"]["format"]["schema"]
    assert wire_schema["additionalProperties"] is False and "minLength" not in wire_schema["properties"]["city"]
    assert "temperature" not in body and "thinking" not in body
    assert reply.usage == {"input_tokens": 112, "output_tokens": 5, "cached_tokens": 100}


def test_claude_fast_model_goes_without_server_fallback(claude):
    claude.reply(claude_message([{"type": "text", "text": "ok"}]))
    ask("ping", model="fast")
    sent = claude.requests[0]
    assert sent["body"]["model"] == "claude-haiku-5-5" and "fallbacks" not in sent["body"]
    assert "server-side-fallback" not in sent["headers"].get("anthropic-beta", "")


def test_claude_platform_without_fallbacks_gets_a_plain_retry(claude):
    claude.reply({"type": "error", "error": {"type": "invalid_request_error",
                                             "message": "fallbacks: Extra inputs are not permitted"}}, status=400)
    claude.reply(claude_message([{"type": "text", "text": "hello"}]))
    assert ask("hi").text == "hello"
    assert "fallbacks" in claude.requests[0]["body"] and "fallbacks" not in claude.requests[1]["body"]


def test_claude_bad_key_is_an_auth_error_that_names_the_fix(claude):
    claude.reply({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}, status=401)
    with pytest.raises(LabError) as failure:
        ask("hi")
    assert failure.value.kind == "auth" and "ant auth login" in str(failure.value)


def test_claude_refusal_is_not_treated_as_an_answer(claude):
    claude.reply(claude_message([], stop="refusal"))
    with pytest.raises(LabError) as failure:
        ask("extract", schema=SCHEMA)
    assert failure.value.kind == "refusal"


def test_claude_tool_round_trip_sends_results_back_in_one_message_with_the_thinking(claude):
    @tool
    def weather(city: str) -> str:
        "Weather for a city."
        return f"Sunny in {city}"

    claude.reply(claude_message([
        {"type": "thinking", "thinking": "", "signature": "sig-abc"},
        {"type": "tool_use", "id": "tu_1", "name": "weather", "input": {"city": "Madrid"}},
        {"type": "tool_use", "id": "tu_2", "name": "weather", "input": {"city": "Soria"}},
    ], stop="tool_use"))
    claude.reply(claude_message([{"type": "text", "text": "Sunny in both."}]))
    run = Agent([weather], system="You report the weather.", trace=False).run("Madrid and Soria?")

    assert run.ok and run.answer == "Sunny in both." and [c["outcome"] for c in run.calls] == ["ok", "ok"]
    first, second = (r["body"] for r in claude.requests)
    assert first["tools"][0]["input_schema"]["required"] == ["city"] and "tool_choice" not in first
    assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user"]
    assistant, results = second["messages"][1]["content"], second["messages"][2]["content"]
    assert assistant[0] == {"type": "thinking", "thinking": "", "signature": "sig-abc"}      # passed back unchanged
    assert [b["tool_use_id"] for b in results] == ["tu_1", "tu_2"]
    assert results[0]["content"].startswith("<untrusted") and "Sunny in Madrid" in results[0]["content"]


def test_claude_stream_yields_text_and_the_final_reply(claude):
    claude.reply(sse([
        ("message_start", {"type": "message_start", "message": claude_message([], stop=None)}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hola "}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Fer"}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                           "usage": {"output_tokens": 3}}),
        ("message_stop", {"type": "message_stop"}),
    ]), kind="text/event-stream")
    s = stream("saluda")
    assert list(s) == ["Hola ", "Fer"] and s.reply.text == "Hola Fer" and s.reply.stop == "end"
    assert claude.requests[0]["body"]["stream"] is True


# ---- any OpenAI-compatible endpoint, standard library only ----------------- #

def completion(message, finish="stop"):
    return {"model": "some-model", "choices": [{"message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 4}}


def test_openai_request_and_reply(openai):
    openai.reply(completion({"role": "assistant", "content": '{"city": "Lisboa"}'}))
    reply = ask("Capital of Portugal?", system="Be brief.", schema=SCHEMA)
    sent = openai.requests[0]
    assert reply.data == {"city": "Lisboa"} and reply.provider == "openai" and reply.model == "some-model"
    assert sent["path"] == "/v1/chat/completions" and sent["headers"]["authorization"] == "Bearer test-key-not-real"
    assert sent["body"]["messages"][0] == {"role": "system", "content": "Be brief."}
    assert sent["body"]["response_format"]["type"] == "json_schema"
    assert reply.usage["input_tokens"] == 9 and reply.usage["output_tokens"] == 4


def test_openai_endpoint_without_json_schema_degrades_instead_of_failing(openai):
    openai.reply({"error": {"message": "response_format json_schema is not supported"}}, status=400)
    openai.reply(completion({"role": "assistant", "content": 'Here: {"city": "Oporto"}'}))
    assert ask("Second city?", schema=SCHEMA).data == {"city": "Oporto"}
    assert openai.requests[1]["body"].get("response_format", {}).get("type") != "json_schema"


def test_openai_tool_round_trip(openai):
    @tool
    def weather(city: str) -> str:
        "Weather for a city."
        return f"Rain in {city}"

    openai.reply(completion({"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": "weather", "arguments": '{"city": "Vigo"}'}}]},
        finish="tool_calls"))
    openai.reply(completion({"role": "assistant", "content": "It rains in Vigo."}))
    run = Agent([weather], system="Weather.", trace=False).run("Vigo?")
    assert run.ok and run.answer == "It rains in Vigo."
    second = openai.requests[1]["body"]["messages"]
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == "call_1"
    assert second[-2]["tool_calls"][0]["function"]["name"] == "weather"
    assert openai.requests[0]["body"]["tools"][0]["function"]["parameters"]["required"] == ["city"]


def test_openai_stream(openai):
    chunks = [{"choices": [{"delta": {"content": "Bom "}}]}, {"choices": [{"delta": {"content": "dia"}}]},
              {"choices": [{"delta": {}, "finish_reason": "stop"}]}]
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    openai.reply(body.encode(), kind="text/event-stream")
    s = stream("saluda")
    assert "".join(s) == "Bom dia" and s.reply.text == "Bom dia" and s.reply.stop == "end"


def test_openai_wrong_key_is_an_auth_error(openai):
    openai.reply({"error": {"message": "Incorrect API key provided"}}, status=401)
    with pytest.raises(LabError) as failure:
        ask("hi")
    assert failure.value.kind == "auth"
