"""A chat page for a demo, in one command and with nothing to install.

    lab ui --target app.main:answer

`answer(message)` may return a string, a dict (shown as JSON) or yield pieces of
text, which appear as they are produced. It listens on this machine only.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title><style>
:root{color-scheme:light dark;--bg:#f6f4ef;--fg:#1d1b18;--card:#fff;--line:#d9d4c8;--accent:#3d5a45}
@media(prefers-color-scheme:dark){:root{--bg:#171613;--fg:#ece8df;--card:#22201c;--line:#3a362f;--accent:#9dc3a6}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif;
display:flex;flex-direction:column;height:100dvh}header{padding:14px 20px;border-bottom:1px solid var(--line);
font-weight:600}main{flex:1;overflow-y:auto;padding:20px;display:flex;flex-direction:column;gap:12px}
.m{max-width:min(720px,92%);padding:10px 14px;border-radius:12px;white-space:pre-wrap;overflow-wrap:anywhere}
.u{align-self:flex-end;background:var(--accent);color:var(--bg)}.a{align-self:flex-start;background:var(--card);
border:1px solid var(--line)}.e{border-color:#b3452f;color:#b3452f}form{display:flex;gap:8px;padding:14px 20px;
border-top:1px solid var(--line)}input{flex:1;padding:11px 13px;border-radius:10px;border:1px solid var(--line);
background:var(--card);color:var(--fg);font:inherit}button{padding:11px 18px;border:0;border-radius:10px;
background:var(--accent);color:var(--bg);font:inherit;font-weight:600;cursor:pointer}button:disabled{opacity:.5}
</style></head><body><header>__TITLE__</header><main id="log"></main>
<form id="f"><input id="q" placeholder="__HINT__" autocomplete="off" autofocus><button id="b">Send</button></form>
<script>
const log=document.getElementById('log'),f=document.getElementById('f'),q=document.getElementById('q'),
b=document.getElementById('b');
function add(c,t){const d=document.createElement('div');d.className='m '+c;d.textContent=t;log.append(d);
log.scrollTop=log.scrollHeight;return d}
f.onsubmit=async e=>{e.preventDefault();const text=q.value.trim();if(!text)return;q.value='';b.disabled=true;
add('u',text);const out=add('a','');try{const r=await fetch('/api/chat',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text})});
if(!r.ok){out.classList.add('e');out.textContent=await r.text()}else{const rd=r.body.getReader(),
dc=new TextDecoder();for(;;){const{done,value}=await rd.read();if(done)break;
out.textContent+=dc.decode(value,{stream:true});log.scrollTop=log.scrollHeight}}}
catch(err){out.classList.add('e');out.textContent='Connection lost: '+err.message}
b.disabled=false;q.focus()};
</script></body></html>"""


def _pieces(result: Any) -> Iterator[str]:
    if isinstance(result, str):
        yield result
    elif isinstance(result, (dict, list)):
        yield json.dumps(result, ensure_ascii=False, indent=2)
    elif hasattr(result, "__iter__"):
        for piece in result:
            yield str(piece)
    else:
        yield str(result)


def handler(target: Callable[[str], Any], title: str, hint: str) -> type[BaseHTTPRequestHandler]:
    page = PAGE.replace("__TITLE__", _escape(title)).replace("__HINT__", _escape(hint)).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"      # close after each reply: lets the page read a stream without lengths

        def log_message(self, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            if self.path.split("?")[0] != "/":
                self.send_error(404)
                return
            self._send(200, "text/html; charset=utf-8", page)

        def do_POST(self) -> None:
            if self.path != "/api/chat":
                self.send_error(404)
                return
            # Another page open in the same browser must not be able to talk to this
            # server. Asking for JSON makes the browser check with us first (and it gets
            # no permission); the Host check stops a foreign name that points at 127.0.0.1.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            # Take the body off the wire before any answer, or the sender sees a broken connection.
            raw = self.rfile.read(length) if 0 < length <= 200_000 else b""
            if host not in ("127.0.0.1", "localhost", "::1") or kind != "application/json":
                self._send(403, "text/plain; charset=utf-8", b"This demo only answers its own page.")
                return
            try:
                message = json.loads(raw)["message"]
                if not isinstance(message, str) or not message.strip():
                    raise ValueError("no message")
            except (ValueError, KeyError, TypeError):
                self._send(400, "text/plain; charset=utf-8", b"Send JSON like {\"message\": \"...\"}")
                return
            try:
                stream = _pieces(target(message))
                first = next(stream, "")
            except Exception as e:      # show the demo audience a sentence, keep the detail in the terminal
                print(f"[ui] {type(e).__name__}: {e}")
                self._send(500, "text/plain; charset=utf-8", b"Something went wrong answering that. Try again.")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                for piece in (first, *stream):
                    self.wfile.write(piece.encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionError):
                pass
            except Exception as e:
                print(f"[ui] {type(e).__name__}: {e}")
                self.wfile.write(b"\n[the answer stopped early]")

        def _send(self, status: int, kind: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def serve(target: Callable[[str], Any], *, port: int = 8000, title: str = "Demo", hint: str = "Ask something",
          host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Build the server (call `.serve_forever()` on it)."""
    return ThreadingHTTPServer((host, port), handler(target, title, hint))
