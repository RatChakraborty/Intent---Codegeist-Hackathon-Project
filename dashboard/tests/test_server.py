"""Security checklist (A.7) and API behavior."""
import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import serve
import sources
from conftest import SECRET_TOKEN, SECRET_URL

STATIC = Path(serve.__file__).resolve().parent / "static"


@pytest.fixture()
def server(repo):
    srv, state = serve.make_server(repo, port=18765)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, state
    srv.shutdown()
    srv.server_close()


def req(state, method, path, token=True, host=None, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", state.port, timeout=30)
    h = {"Host": host or f"127.0.0.1:{state.port}"}
    if token:
        h["X-Dashboard-Token"] = state.token if token is True else token
    if body is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r, data


def test_binds_loopback_only(server):
    srv, _ = server
    assert srv.server_address[0] == "127.0.0.1"


def test_token_and_host(server):
    _, st = server
    assert req(st, "GET", "/api/overview", token=False)[0].status == 403
    assert req(st, "GET", "/api/overview", token="wrong")[0].status == 403
    assert req(st, "GET", "/api/overview", host="evil.example:80")[0].status == 403
    assert req(st, "GET", "/", host="evil.example:80")[0].status == 403
    assert req(st, "POST", "/api/recheck", token=False)[0].status == 403
    assert req(st, "GET", "/api/overview")[0].status == 200
    assert req(st, "GET", "/api/overview", host=f"localhost:{st.port}")[0].status == 200


@pytest.mark.parametrize("path", ["/static/../serve.py", "/static/%2e%2e/serve.py", "/static/..%2fserve.py",
                                  "/static/%2e%2e%2fsources.py", "/static//etc/passwd", "/../serve.py"])
def test_static_traversal(server, path):
    _, st = server
    r, data = req(st, "GET", path, token=False)
    assert r.status in (403, 404)
    assert b"def " not in data


def test_headers_on_every_response(server):
    _, st = server
    for path, token in (("/", False), ("/static/app.js", False), ("/api/overview", True), ("/api/overview", False),
                        ("/nope", False)):
        r, _ = req(st, "GET", path, token=token)
        assert r.getheader("Content-Security-Policy", "").startswith("default-src 'self'")
        assert r.getheader("X-Content-Type-Options") == "nosniff"
        assert r.getheader("Referrer-Policy") == "no-referrer"
        assert r.getheader("Cache-Control") == "no-store"


def test_secrets_never_in_responses(server):
    _, st = server
    paths = ["/api/overview", "/api/diff", "/api/context/draft"] + [f"/api/call/{n}" for n in range(8)]
    for p in paths:
        _, data = req(st, "GET", p)
        assert SECRET_URL.encode() not in data and SECRET_TOKEN.encode() not in data, p


def test_etag(server):
    _, st = server
    r, _ = req(st, "GET", "/api/overview")
    tag = r.getheader("ETag")
    assert tag
    r2, data = req(st, "GET", "/api/overview", headers={"If-None-Match": tag})
    assert r2.status == 304 and data == b""


def test_call_endpoint(server):
    _, st = server
    r, data = req(st, "GET", "/api/call/1")
    assert r.status == 200 and "change" in json.loads(data)
    assert req(st, "GET", "/api/call/999")[0].status == 404


def test_recheck_reports_ollama_down(server):
    _, st = server
    r, data = req(st, "POST", "/api/recheck")
    assert r.status == 200
    rid = json.loads(data)["id"]
    import time
    for _ in range(50):
        out = json.loads(req(st, "GET", f"/api/recheck/{rid}")[1])
        if out["state"] != "running":
            break
        time.sleep(0.1)
    assert out["state"] == "failed" and "Ollama is not running" in out["error"]


class _Trigger(BaseHTTPRequestHandler):
    status = 200
    seen: list = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        _Trigger.seen.append((self.headers.get("x-intent-token"), json.loads(body)))
        self.send_response(_Trigger.status)
        self.end_headers()
        self.wfile.write(b'{"ok":true}' if _Trigger.status == 200 else b"no")

    def log_message(self, *a):
        pass


@pytest.mark.parametrize("status", [200, 401, 404])
def test_context_write_hides_secrets(repo, status):
    trig = HTTPServer(("127.0.0.1", 0), _Trigger)
    threading.Thread(target=trig.serve_forever, daemon=True).start()
    _Trigger.status, _Trigger.seen = status, []
    url = f"http://127.0.0.1:{trig.server_address[1]}/webtrigger-{SECRET_URL[-6:]}"
    cfg = json.loads((repo / ".intent" / "config.json").read_text())
    cfg["url"] = url
    (repo / ".intent" / "config.json").write_text(json.dumps(cfg))
    srv, st = serve.make_server(repo, port=18800)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r, data = req(st, "POST", "/api/context", body={"text": "Project summary"})
        assert url.encode() not in data and SECRET_TOKEN.encode() not in data
        assert _Trigger.seen and _Trigger.seen[0][0] == SECRET_TOKEN
        assert _Trigger.seen[0][1] == {"kind": "context", "issueKey": "DEMO-1", "text": "Project summary"}
        assert (r.status == 200) == (status == 200)
        assert req(st, "POST", "/api/context", body={"text": "x" * 8001})[0].status == 400
    finally:
        srv.shutdown(); srv.server_close(); trig.shutdown(); trig.server_close()


def test_page_never_uses_innerhtml():
    js = (STATIC / "app.js").read_text()
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert bad not in js
    html = (STATIC / "index.html").read_text()
    assert "http://" not in html and "https://" not in html  # no CDN
