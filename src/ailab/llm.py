"""One way to ask a model, whichever provider the event hands you.

    from ailab import ask
    ask("Summarise this in one line: ...").text
    ask("Extract the invoice", schema=INVOICE).data      # checked against the schema

Providers:
  claude   the official Anthropic SDK (`pip install ailab[claude]`)
  openai   any OpenAI-compatible endpoint (OpenAI, Gemini, Mistral, Groq, Ollama,
           vLLM...) over the standard library, so it needs nothing installed
  fake     an offline stand-in, for wiring and tests
You can also pass your own callable as `provider=` (see `Scripted`).

Every call goes through the tape (record / replay) and the trace (audit trail).
"""
from __future__ import annotations

import base64
import http.client
import json
import mimetypes
import os
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config
from . import schema as jsonschema
from .tape import Tape
from .trace import Trace, cost_usd

_RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
# Models whose refusals the Claude API can re-run on a fallback model server-side.
_NO_SERVER_FALLBACK = ("claude-haiku",)
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LabError(RuntimeError):
    """A failure the caller can act on. `kind` says which: config, auth,
    rate_limit, network, bad_request, provider, schema, refusal, max_tokens."""

    def __init__(self, message: str, kind: str = "provider"):
        super().__init__(message)
        self.kind = kind


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class Reply:
    text: str = ""
    data: Any = None                 # the parsed, schema-checked value, when a schema was given
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop: str = "end"                # end | tool_use | max_tokens | refusal | schema_failed | pause
    usage: dict = field(default_factory=dict)
    model: str = ""
    provider: str = ""
    ms: int = 0
    replayed: bool = False
    native: Any = field(default=None, repr=False, compare=False)

    @property
    def ok(self) -> bool:
        return self.stop in ("end", "tool_use")

    def as_message(self) -> dict:
        """This reply as the assistant turn to append to the conversation. It keeps
        the provider's own blocks, which must go back unchanged on the next request."""
        message: dict = {"role": "assistant", "content": self.text}
        if self.tool_calls:
            message["tool_calls"] = [{"id": c.id, "name": c.name, "args": c.args} for c in self.tool_calls]
        if self.native is not None:
            message["_native"] = (self.provider, self.native)
        return message

    def to_dict(self) -> dict:
        return {"text": self.text, "data": self.data, "stop": self.stop, "usage": self.usage,
                "model": self.model, "provider": self.provider,
                "tool_calls": [{"id": c.id, "name": c.name, "args": c.args} for c in self.tool_calls]}

    @classmethod
    def from_dict(cls, d: dict, **extra: Any) -> Reply:
        calls = [ToolCall(c["id"], c["name"], c.get("args") or {}) for c in d.get("tool_calls") or []]
        return cls(text=d.get("text") or "", data=d.get("data"), tool_calls=calls,
                   stop=d.get("stop") or "end", usage=d.get("usage") or {},
                   model=d.get("model") or "", provider=d.get("provider") or "", **extra)


# --------------------------------------------------------------------------- #
# Message parts
# --------------------------------------------------------------------------- #

def image(source: str | bytes | Path, media_type: str | None = None) -> dict:
    """An image to put in a user message: a path, raw bytes or an http(s) URL."""
    if isinstance(source, str) and source.startswith(("http://", "https://")):
        return {"type": "image", "url": source}
    if isinstance(source, (str, Path)):
        media_type = media_type or mimetypes.guess_type(str(source))[0]
        source = Path(source).read_bytes()
    return {"type": "image", "media_type": media_type or "image/png",
            "data": base64.standard_b64encode(source).decode("ascii")}


def pdf(source: str | bytes | Path, name: str | None = None) -> dict:
    """A PDF to put in a user message (Claude reads it natively)."""
    if isinstance(source, (str, Path)):
        name = name or Path(source).name
        source = Path(source).read_bytes()
    return {"type": "pdf", "name": name or "document.pdf",
            "data": base64.standard_b64encode(source).decode("ascii")}


def _messages(prompt: str | list, extra: list | None = None) -> list[dict]:
    if isinstance(prompt, str):
        content: Any = [{"type": "text", "text": prompt}, *extra] if extra else prompt
        return [{"role": "user", "content": content}]
    return list(prompt)


def _tool_specs(tools: list | None) -> list[dict]:
    specs = []
    for tool in tools or []:
        get = tool.get if isinstance(tool, dict) else lambda k, d=None, t=tool: getattr(t, k, d)
        specs.append({"name": get("name"), "description": get("description") or "",
                      "schema": get("schema") or {"type": "object", "properties": {}}})
    return specs


def _public(messages: list[dict]) -> list[dict]:
    """Messages without the private provider blocks (keys starting with `_`)."""
    return [{k: v for k, v in m.items() if not k.startswith("_")} for m in messages]


# --------------------------------------------------------------------------- #
# Provider: Claude (official SDK)
# --------------------------------------------------------------------------- #

def _claude_client():
    try:
        import anthropic
    except ImportError as e:
        raise LabError(
            "Claude needs the official SDK. Install it with: uv add anthropic "
            "(or: uv tool install 'ailab[claude]')", "config") from e
    return anthropic, anthropic.Anthropic()


def _claude_content(content: Any) -> Any:
    if isinstance(content, str):
        return content
    media, text = [], []
    for part in content:
        kind = part.get("type")
        if kind == "text":
            text.append({"type": "text", "text": part["text"]})
        elif kind == "image" and "url" in part:
            media.append({"type": "image", "source": {"type": "url", "url": part["url"]}})
        elif kind == "image":
            media.append({"type": "image", "source": {
                "type": "base64", "media_type": part["media_type"], "data": part["data"]}})
        elif kind == "pdf":
            media.append({"type": "document", "source": {
                "type": "base64", "media_type": "application/pdf", "data": part["data"]}})
        else:
            raise LabError(f"unknown message part type {kind!r}", "bad_request")
    return media + text  # documents and images go before the text


def _claude_messages(messages: list[dict]) -> list[dict]:
    wire: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": str(m["content"])}
            if m.get("is_error"):
                block["is_error"] = True
            # Every result of one turn goes back in a single user message.
            if wire and wire[-1]["role"] == "user" and wire[-1].get("_results"):
                wire[-1]["content"].append(block)
            else:
                wire.append({"role": "user", "content": [block], "_results": True})
        elif role == "assistant":
            native = m.get("_native")
            if native and native[0] == "claude":
                wire.append({"role": "assistant", "content": native[1]})
                continue
            blocks: list[dict] = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]}
                       for c in m.get("tool_calls") or []]
            wire.append({"role": "assistant", "content": blocks or ""})
        else:
            wire.append({"role": "user", "content": _claude_content(m["content"])})
    return [{k: v for k, v in m.items() if k != "_results"} for m in wire]


def _claude_kwargs(request: dict) -> dict:
    kwargs: dict = {
        "model": request["model"],
        "max_tokens": request["max_tokens"],
        "messages": _claude_messages(request["messages"]),
        "cache_control": {"type": "ephemeral"},   # cache the stable prefix automatically
    }
    if request["system"]:
        kwargs["system"] = request["system"]
    output: dict = {}
    if request["effort"]:
        output["effort"] = request["effort"]
    if request["schema"]:
        output["format"] = {"type": "json_schema", "schema": jsonschema.for_wire(request["schema"])}
    if output:
        kwargs["output_config"] = output
    if request["tools"]:
        kwargs["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]}
                           for t in request["tools"]]
    return kwargs


def _claude_fallbacks(model: str) -> bool:
    if os.environ.get("LAB_CLAUDE_FALLBACKS", "1") in ("0", "false", "off"):
        return False
    return not model.startswith(_NO_SERVER_FALLBACK)


_CLAUDE_STOPS = {"end_turn": "end", "stop_sequence": "end", "tool_use": "tool_use", "max_tokens": "max_tokens",
                 "refusal": "refusal", "schema_enforcement_failed": "schema_failed", "pause_turn": "pause"}


def _claude_reply(message: Any) -> Reply:
    texts = [b.text for b in message.content if b.type == "text"]
    calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in message.content if b.type == "tool_use"]
    stop = _CLAUDE_STOPS.get(message.stop_reason or "", message.stop_reason or "end")
    usage = message.usage
    cached = getattr(usage, "cache_read_input_tokens", 0) or 0
    written = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return Reply(
        text="".join(texts), tool_calls=calls if stop == "tool_use" else [], stop=stop,
        usage={"input_tokens": (usage.input_tokens or 0) + cached + written,
               "output_tokens": usage.output_tokens or 0, "cached_tokens": cached},
        model=message.model, provider="claude", native=message.content,
        data=texts[-1] if texts else "",  # the JSON, when asked for, is the last text block
    )


def _claude_errors(anthropic: Any, error: Exception) -> LabError:
    if isinstance(error, anthropic.AuthenticationError):
        return LabError("Claude rejected the credentials. Sign in with `ant auth login` "
                        "or set ANTHROPIC_API_KEY.", "auth")
    if isinstance(error, anthropic.PermissionDeniedError):
        return LabError(f"Claude: this key may not do that: {error}", "auth")
    if isinstance(error, anthropic.NotFoundError):
        return LabError(f"Claude: model or endpoint not found: {error}", "bad_request")
    if isinstance(error, anthropic.RateLimitError):
        return LabError("Claude: still rate limited after the SDK's retries.", "rate_limit")
    if isinstance(error, anthropic.BadRequestError):
        return LabError(f"Claude refused the request: {error}", "bad_request")
    if isinstance(error, anthropic.APIStatusError):
        return LabError(f"Claude API error {error.status_code}: {error}", "provider")
    if isinstance(error, anthropic.APIConnectionError):
        return LabError(f"Could not reach the Claude API: {error}", "network")
    return LabError(f"Claude: {type(error).__name__}: {error}", "provider")


def _claude_call(request: dict) -> Reply:
    anthropic, client = _claude_client()
    kwargs = _claude_kwargs(request)
    try:
        if _claude_fallbacks(request["model"]):
            try:
                message = client.beta.messages.create(betas=[_FALLBACK_BETA], fallbacks="default", **kwargs)
            except anthropic.BadRequestError as e:
                if "fallback" not in str(e).lower() and "beta" not in str(e).lower():
                    raise
                message = client.messages.create(**kwargs)  # this platform has no server-side fallback
        else:
            message = client.messages.create(**kwargs)
    except anthropic.APIError as e:
        raise _claude_errors(anthropic, e) from e
    return _claude_reply(message)


def _claude_stream(request: dict) -> Iterator[str | Reply]:
    anthropic, client = _claude_client()
    kwargs = _claude_kwargs(request)
    kwargs["max_tokens"] = max(kwargs["max_tokens"], 32000)  # streaming has no request timeout to fear
    try:
        with client.messages.stream(**kwargs) as stream:
            yield from stream.text_stream
            yield _claude_reply(stream.get_final_message())
    except anthropic.APIError as e:
        raise _claude_errors(anthropic, e) from e


# --------------------------------------------------------------------------- #
# Provider: any OpenAI-compatible endpoint (standard library only)
# --------------------------------------------------------------------------- #

def _openai_target(cfg: dict) -> tuple[str, dict]:
    base = (cfg["base_url"] or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    key = config.api_key("LAB_API_KEY", "OPENAI_API_KEY")
    headers = {"Content-Type": "application/json", "User-Agent": "ailab"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return base, headers


def _openai_content(content: Any) -> Any:
    if isinstance(content, str):
        return content
    parts = []
    for part in content:
        kind = part.get("type")
        if kind == "text":
            parts.append({"type": "text", "text": part["text"]})
        elif kind == "image":
            url = part.get("url") or f"data:{part['media_type']};base64,{part['data']}"
            parts.append({"type": "image_url", "image_url": {"url": url}})
        elif kind == "pdf":
            raise LabError("This endpoint takes no PDF input. Turn it into text first with "
                           "ailab.rag.read_file(path) (needs ailab[docs]), or use Claude.", "bad_request")
        else:
            raise LabError(f"unknown message part type {kind!r}", "bad_request")
    return parts


def _openai_messages(request: dict) -> list[dict]:
    wire: list[dict] = [{"role": "system", "content": request["system"]}] if request["system"] else []
    for m in request["messages"]:
        role = m["role"]
        if role == "tool":
            wire.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": str(m["content"])})
        elif role == "assistant":
            native = m.get("_native")
            if native and native[0] == "openai":
                wire.append(native[1])  # echo the provider's own message (reasoning fields included)
                continue
            message: dict = {"role": "assistant", "content": m.get("content") or None}
            if m.get("tool_calls"):
                message["tool_calls"] = [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}}
                    for c in m["tool_calls"]]
            wire.append(message)
        else:
            wire.append({"role": "user", "content": _openai_content(m["content"])})
    return wire


def _openai_body(request: dict, structured: str) -> dict:
    body: dict = {"model": request["model"], "messages": _openai_messages(request)}
    if request["tools"]:
        body["tools"] = [{"type": "function", "function": {
            "name": t["name"], "description": t["description"], "parameters": t["schema"]}}
            for t in request["tools"]]
    schema = request["schema"]
    if schema and structured == "json_schema":
        wire = jsonschema.for_wire(schema)
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "reply", "schema": wire, "strict": jsonschema.all_required(wire)}}
    elif schema:
        if structured == "json_object":
            body["response_format"] = {"type": "json_object"}
        hint = ("Reply with one JSON value and nothing else. It must fit this JSON Schema:\n"
                + json.dumps(schema, ensure_ascii=False))
        if body["messages"] and body["messages"][0]["role"] == "system":
            body["messages"][0] = {"role": "system", "content": body["messages"][0]["content"] + "\n\n" + hint}
        else:
            body["messages"].insert(0, {"role": "system", "content": hint})
    return body


def _http(url: str, headers: dict, body: dict | None = None, *, timeout: float, retries: int = 2):
    """POST (or GET when body is None) with bounded retries. Returns the open response."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        try:
            return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - the URL is the user's own setting
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:800]
            retryable = e.code in _RETRY_STATUS and "insufficient_quota" not in detail
            if retryable and attempt < retries:
                after = e.headers.get("retry-after", "")
                delay = float(after) if after.replace(".", "", 1).isdigit() else 2 ** attempt + random.random()
                time.sleep(min(20.0, delay))
                continue
            kind = {401: "auth", 403: "auth", 429: "rate_limit"}.get(e.code, "bad_request" if e.code < 500 else "provider")
            raise LabError(f"HTTP {e.code} from {url}: {detail}", kind) from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < retries:
                time.sleep(2 ** attempt + random.random())
                continue
            raise LabError(f"Could not reach {url}: {e}", "network") from e
    raise AssertionError("unreachable")


def _openai_post(request: dict, cfg: dict, *, stream: bool = False):
    """Send the chat request, adapting once to what this endpoint does not accept."""
    base, headers = _openai_target(cfg)
    timeout = float(os.environ.get("LAB_TIMEOUT", "120"))
    modes = ["json_schema", "json_object", "prompt"] if request["schema"] else ["none"]
    token_field = "max_tokens"
    last: LabError | None = None
    for _ in range(4):
        body = _openai_body(request, modes[0])
        if request.get("explicit_max_tokens"):
            body[token_field] = request["max_tokens"]
        if stream:
            body["stream"] = True
        try:
            return _http(f"{base}/chat/completions", headers, body, timeout=timeout)
        except LabError as e:
            text = str(e).lower()
            last = e
            if e.kind != "bad_request":
                raise
            if "max_completion_tokens" in text and token_field == "max_tokens":
                token_field = "max_completion_tokens"
            elif len(modes) > 1 and ("response_format" in text or "json_schema" in text or "schema" in text):
                modes.pop(0)
            else:
                raise
    raise last or LabError("the endpoint kept rejecting the request", "bad_request")


_OPENAI_STOPS = {"stop": "end", "length": "max_tokens", "tool_calls": "tool_use", "function_call": "tool_use",
                 "content_filter": "refusal"}


def _openai_reply(data: dict) -> Reply:
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message")
    if not message:
        error = data.get("error")
        detail = error.get("message") if isinstance(error, dict) else error
        raise LabError(f"the endpoint returned no message: {detail or str(data)[:300]}", "provider")
    calls = []
    for i, call in enumerate(message.get("tool_calls") or []):
        fn = call.get("function") or {}
        raw = fn.get("arguments")
        try:
            args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        except ValueError:
            args = {"INVALID_JSON": raw}
        calls.append(ToolCall(call.get("id") or f"call_{i}", fn.get("name") or "", args if isinstance(args, dict) else {"value": args}))
    usage = data.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    stop = _OPENAI_STOPS.get(choice.get("finish_reason") or "stop", "end")
    if stop in ("max_tokens", "refusal"):
        calls = []                       # a cut-off or filtered reply proposes nothing that may run
    elif calls:
        stop = "tool_use"
    text = message.get("content") or ""
    if isinstance(text, list):  # some servers return content parts
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    return Reply(
        text=text, tool_calls=calls, stop=stop, data=text,
        usage={"input_tokens": usage.get("prompt_tokens") or 0, "output_tokens": usage.get("completion_tokens") or 0,
               "cached_tokens": details.get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0},
        model=data.get("model") or "", provider="openai",
        native={k: v for k, v in message.items() if v is not None},
    )


def _read(response: Any) -> bytes:
    """The body of an open response; a stall or a dropped line is a network error."""
    try:
        with response:
            return response.read()
    except (OSError, http.client.HTTPException) as e:
        raise LabError(f"the connection broke while reading the reply: {type(e).__name__}: {e}", "network") from e


def _openai_call(request: dict, cfg: dict) -> Reply:
    raw = _read(_openai_post(request, cfg))
    try:
        return _openai_reply(json.loads(raw))
    except ValueError as e:
        raise LabError(f"the endpoint returned something that is not JSON: {raw[:200]!r}", "provider") from e


def _openai_stream(request: dict, cfg: dict) -> Iterator[str | Reply]:
    text, stop, model = [], "end", ""
    with _openai_post(request, cfg, stream=True) as response:
        lines = iter(response)
        while True:
            try:
                raw = next(lines, None)
            except (OSError, http.client.HTTPException) as e:
                raise LabError(f"the connection broke in the middle of the answer: {type(e).__name__}", "network") from e
            if raw is None:
                break
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                event = json.loads(payload)
            except ValueError:
                continue
            model = event.get("model") or model
            for choice in event.get("choices") or []:
                piece = (choice.get("delta") or {}).get("content")
                if piece:
                    text.append(piece)
                    yield piece
                if choice.get("finish_reason"):
                    stop = _OPENAI_STOPS.get(choice["finish_reason"], "end")
    yield Reply(text="".join(text), stop=stop, model=model, provider="openai")


# --------------------------------------------------------------------------- #
# Offline providers
# --------------------------------------------------------------------------- #

def _fake_call(request: dict) -> Reply:
    """Deterministic stand-in: fits the schema when there is one, else echoes."""
    if request["schema"]:
        value = jsonschema.sample(request["schema"])
        return Reply(text=json.dumps(value, ensure_ascii=False), data=json.dumps(value, ensure_ascii=False),
                     model="fake", provider="fake")
    asked = ""
    for message in reversed(request["messages"]):
        if message["role"] in ("user", "tool"):
            content = message["content"]
            asked = content if isinstance(content, str) else " ".join(
                p.get("text", "") for p in content if isinstance(p, dict))
            break
    return Reply(text=f"[offline model] {asked[:160]}", model="fake", provider="fake")


class Scripted:
    """A provider that plays a fixed list of replies, for tests and offline demos.

    Each item is text, a dict or list (sent as JSON), a ToolCall or list of ToolCalls
    (a tool-use turn), a Reply, or a function of the request returning any of those."""

    def __init__(self, replies: list):
        self.replies, self.requests = list(replies), []

    def __call__(self, request: dict) -> Reply:
        self.requests.append(request)
        if not self.replies:
            raise LabError("the scripted model ran out of replies", "provider")
        item = self.replies.pop(0)
        if callable(item) and not isinstance(item, (Reply, ToolCall)):
            item = item(request)
        return _coerce(item)


def _coerce(item: Any) -> Reply:
    if isinstance(item, Reply):
        return item
    if isinstance(item, ToolCall):
        item = [item]
    if isinstance(item, list) and item and all(isinstance(c, ToolCall) for c in item):
        return Reply(tool_calls=item, stop="tool_use", model="scripted", provider="scripted")
    if isinstance(item, (dict, list)):
        text = json.dumps(item, ensure_ascii=False)
        return Reply(text=text, data=text, model="scripted", provider="scripted")
    return Reply(text=str(item), data=str(item), model="scripted", provider="scripted")


# --------------------------------------------------------------------------- #
# Resolution: which provider, which model
# --------------------------------------------------------------------------- #

def resolve_provider(cfg: dict) -> str:
    """The provider name for these settings; raises LabError('config') when none is set."""
    name = (cfg.get("provider") or "").lower()
    if name:
        if name not in ("claude", "openai", "fake"):
            raise LabError(f"LAB_PROVIDER must be claude, openai or fake, got {name!r}", "config")
        return name
    if cfg.get("base_url") or config.api_key("LAB_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        return "openai"
    signed_in = (Path.home() / ".config" / "anthropic").is_dir()
    if config.api_key("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN") or signed_in:
        return "claude"
    raise LabError(
        "No model provider is configured. Choose one:\n"
        "  Claude            ant auth login            (or set ANTHROPIC_API_KEY)\n"
        "  OpenAI-compatible set LAB_BASE_URL, LAB_API_KEY and LAB_MODEL\n"
        "  Offline           set LAB_PROVIDER=fake\n"
        "Put keys in .env, never in code. `lab doctor` shows what is set.", "config")


def resolve_model(cfg: dict, provider: str, model: str) -> str:
    """Turn `smart` / `fast` into a model id; anything else is taken as an id."""
    if model not in ("smart", "fast"):
        return model
    chosen = cfg["models"].get(model) or cfg["models"].get("smart")
    if chosen:
        return chosen
    if provider == "claude":
        return config.CLAUDE_MODELS[model]
    if provider == "fake":
        return "fake"
    raise LabError("Set LAB_MODEL to the model this endpoint should use "
                   "(`lab models` lists what it offers).", "config")


def _prepare(prompt, system, model, schema, tools, max_tokens, effort, provider, root, attach=None):
    cfg = config.settings(root)
    if callable(provider):
        name, call = getattr(provider, "name", "custom"), provider
    else:
        name = resolve_provider({**cfg, "provider": provider or cfg["provider"]})
        call = None
    request = {
        "model": resolve_model(cfg, name, model) if not callable(provider) or model not in ("smart", "fast") else model,
        "system": system or "",
        "messages": _messages(prompt, attach),
        "schema": schema,
        "tools": _tool_specs(tools),
        "effort": effort or cfg["effort"],
        "max_tokens": int(max_tokens or cfg["max_tokens"]),
        "explicit_max_tokens": bool(max_tokens),
    }
    return cfg, name, call, request


def _key_request(request: dict) -> dict:
    return {**{k: v for k, v in request.items() if k != "explicit_max_tokens"},
            "messages": _public(request["messages"])}


def _tape(cfg: dict, tape: Tape | bool | None) -> Tape | None:
    if tape is False:
        return None
    if isinstance(tape, Tape):
        return tape
    if cfg["tape"] == "off":
        return None
    return Tape(Path(cfg["root"]) / cfg["tape_file"], cfg["tape"])


def _trace(cfg: dict, trace: Trace | bool | None) -> Trace:
    if trace is False:
        return Trace(None)
    if isinstance(trace, Trace):
        return trace
    # Only write a trail inside a lab workspace; a bare script leaves no files behind.
    inside = (Path(cfg["root"]) / config.STATE_DIR).is_dir()
    return Trace(Path(cfg["root"]) / cfg["trace_file"] if inside else None)


def _dispatch(name: str, call: Callable | None, request: dict, cfg: dict) -> Reply:
    if call is not None:
        return _coerce(call(request))
    if name == "claude":
        return _claude_call(request)
    if name == "openai":
        return _openai_call(request, cfg)
    return _fake_call(request)


def _log(trace: Trace, reply: Reply, request: dict, cfg: dict) -> None:
    prices = (cfg.get("extra") or {}).get("prices")
    trace.log("llm", model=reply.model or request["model"], provider=reply.provider, ms=reply.ms,
              stop=reply.stop, usage=reply.usage, replayed=reply.replayed, schema=bool(request["schema"]),
              tools=len(request["tools"]), cost_usd=None if reply.replayed else cost_usd(reply.model, reply.usage, prices))


# --------------------------------------------------------------------------- #
# The public calls
# --------------------------------------------------------------------------- #

def ask(prompt: str | list, *, system: str | None = None, model: str = "smart", schema: dict | None = None,
        tools: list | None = None, attach: list | None = None, max_tokens: int | None = None,
        effort: str | None = None, provider: str | Callable | None = None, tape: Tape | bool | None = None,
        trace: Trace | bool | None = None, repair: int = 1, root: Path | None = None) -> Reply:
    """Ask a model once and return its Reply.

    prompt: a string, or the whole message list. attach: images or PDFs for a
    string prompt (see `image`, `pdf`). model: `smart`, `fast` or a model id.
    schema: a JSON Schema; the reply is parsed and checked into `reply.data`, with
    `repair` extra attempts that show the model what was wrong. tools: what the
    model may call (it only proposes; see `ailab.agent` to run them).
    """
    cfg, name, call, request = _prepare(prompt, system, model, schema, tools, max_tokens, effort, provider, root, attach)
    tape_, trace_ = _tape(cfg, tape), _trace(cfg, trace)
    attempts = 0
    unsaved: list[tuple[dict, dict]] = []      # replies that go on the tape only if the data ends up valid
    while True:
        reply = _once(name, call, request, cfg, tape_, trace_, unsaved if schema else None)
        if not schema or reply.stop == "tool_use":   # a tool call is not the final data: hand it back as it is
            reply.data = None
            return reply
        if reply.stop in ("refusal", "max_tokens"):
            raise LabError(f"no usable output: the model stopped with {reply.stop!r}", reply.stop)
        problems: list[str]
        try:
            value = jsonschema.read_json(reply.data if isinstance(reply.data, str) else reply.text)
            problems = jsonschema.validate(value, schema)
        except ValueError as e:
            value, problems = None, [str(e)]
        if not problems and reply.stop != "schema_failed":
            for key, recorded in unsaved:
                tape_.put(key, recorded)
            reply.data = value
            return reply
        attempts += 1
        if attempts > repair:
            trace_.log("error", what="schema", problems=problems[:5])
            raise LabError("the reply did not fit the schema: " + "; ".join(problems[:5] or [reply.stop]), "schema")
        if reply.stop != "schema_failed":  # show the model its own mistake; a failed enforcement is simply resent
            request = {**request, "messages": [
                *request["messages"], reply.as_message(),
                {"role": "user", "content": "That reply does not fit the schema:\n- " + "\n- ".join(problems[:8])
                 + "\nReply again with only the corrected JSON."}]}


def _once(name: str, call: Callable | None, request: dict, cfg: dict, tape: Tape | None, trace: Trace,
          unsaved: list | None = None) -> Reply:
    """One request. With `unsaved`, a new reply is handed back to the caller to
    record later instead of going straight onto the tape."""
    key = _key_request(request)
    recorded = tape.get(key) if tape is not None else None
    if recorded is not None:
        reply = Reply.from_dict(recorded, replayed=True)
        reply.data = reply.text
    else:
        started = time.monotonic()
        try:
            reply = _dispatch(name, call, request, cfg)
        except LabError as e:
            trace.log("error", what="llm", kind=e.kind, message=str(e)[:300])
            raise
        reply.ms = int((time.monotonic() - started) * 1000)
        reply.provider = reply.provider or name
        if tape is not None and reply.ok:
            if unsaved is None:
                tape.put(key, {**reply.to_dict(), "data": None})
            else:
                unsaved.append((key, {**reply.to_dict(), "data": None}))
    _log(trace, reply, request, cfg)
    return reply


class Stream:
    """Iterate to receive text as it arrives; `.reply` holds the whole Reply after."""

    def __init__(self, source: Iterator[str | Reply], done: Callable[[Reply], None]):
        self._source, self._done, self.reply = source, done, None

    def __iter__(self) -> Iterator[str]:
        started = time.monotonic()
        for item in self._source:
            if isinstance(item, Reply):
                item.ms = item.ms or int((time.monotonic() - started) * 1000)
                self.reply = item
                self._done(item)
            else:
                yield item


def stream(prompt: str | list, *, system: str | None = None, model: str = "smart", attach: list | None = None,
           max_tokens: int | None = None, effort: str | None = None, provider: str | Callable | None = None,
           tape: Tape | bool | None = None, trace: Trace | bool | None = None, root: Path | None = None) -> Stream:
    """Like `ask`, for text you want to show as it is written (chat interfaces)."""
    cfg, name, call, request = _prepare(prompt, system, model, None, None, max_tokens, effort, provider, root, attach)
    tape_, trace_ = _tape(cfg, tape), _trace(cfg, trace)
    key = _key_request(request)
    recorded = tape_.get(key) if tape_ is not None else None

    def words(reply: Reply) -> Iterator[str | Reply]:
        delay = float(os.environ.get("LAB_REPLAY_DELAY", "0"))
        for piece in reply.text.split(" "):
            if delay:
                time.sleep(delay)
            yield piece + " "
        yield reply

    def finish(reply: Reply) -> None:
        reply.provider = reply.provider or name
        if tape_ is not None and reply.ok and not reply.replayed:
            tape_.put(key, {**reply.to_dict(), "data": None})
        _log(trace_, reply, request, cfg)

    if recorded is not None:
        source = words(Reply.from_dict(recorded, replayed=True))
    elif call is not None or name == "fake":
        source = words(_dispatch(name, call, request, cfg))
    elif name == "claude":
        source = _claude_stream(request)
    else:
        source = _openai_stream(request, cfg)
    return Stream(source, finish)


def models(provider: str | None = None, root: Path | None = None) -> list[str]:
    """The model ids the configured provider offers."""
    cfg = config.settings(root)
    name = resolve_provider({**cfg, "provider": provider or cfg["provider"]})
    if name == "fake":
        return ["fake"]
    if name == "claude":
        anthropic, client = _claude_client()
        try:
            return [m.id for m in client.models.list()]
        except anthropic.APIError as e:
            raise _claude_errors(anthropic, e) from e
    base, headers = _openai_target(cfg)
    data = json.loads(_read(_http(f"{base}/models", headers, timeout=30)))
    return sorted(m.get("id", "") for m in data.get("data", []) if m.get("id"))


def embed(texts: list[str], *, model: str | None = None, root: Path | None = None) -> list[list[float]]:
    """Vectors for `texts` from an OpenAI-compatible /embeddings endpoint.

    Set LAB_EMBED_MODEL (and LAB_EMBED_BASE_URL / LAB_EMBED_API_KEY when it is not
    the chat endpoint). Search works without it: see `ailab.rag`."""
    cfg = config.settings(root)
    model = model or cfg["embed_model"]
    if not model:
        raise LabError("Set LAB_EMBED_MODEL to use embeddings (search works without them).", "config")
    base = (cfg["embed_base_url"] or cfg["base_url"] or os.environ.get("OPENAI_BASE_URL")
            or "https://api.openai.com/v1").rstrip("/")
    key = config.api_key("LAB_EMBED_API_KEY", "LAB_API_KEY", "OPENAI_API_KEY")
    headers = {"Content-Type": "application/json", "User-Agent": "ailab"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    vectors: list[list[float]] = []
    for start in range(0, len(texts), 64):
        batch = texts[start:start + 64]
        data = json.loads(_read(_http(f"{base}/embeddings", headers, {"model": model, "input": batch}, timeout=120)))
        rows = sorted(data.get("data", []), key=lambda row: row.get("index", 0))
        if len(rows) != len(batch):
            raise LabError("the embeddings endpoint returned a different number of vectors", "provider")
        vectors += [row["embedding"] for row in rows]
    return vectors
