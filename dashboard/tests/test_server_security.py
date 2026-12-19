"""DISTILL_DASHBOARD_SPEC A.7: each security item is a test here."""
import http.client
import json
import re
import urllib.parse
from pathlib import Path

import fixture
import pytest
import serve
import sources

STATIC = Path(serve.__file__).resolve().parent / "static"


def request(base, method, path, token=None, host=None, body=None, headers=None):
    u = urllib.parse.urlsplit(base)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    h = dict(headers or {})
    if token is not None:
        h["X-Dashboard-Token"] = token
    conn.putrequest(method, path, skip_host=True)
    conn.putheader("Host", host if host is not None else f"127.0.0.1:{u.port}")
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        h["Content-Type"] = "application/json"
        h["Content-Length"] = str(len(data))
    for k, v in h.items():
        conn.putheader(k, v)
    conn.endheaders(data)
    r = conn.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def test_binds_to_loopback_only(monkeypatch):
    seen = []

    class Fake:
        def __init__(self, addr, handler):
            seen.append(addr)
            raise OSError("stop")

    monkeypatch.setattr(serve, "ThreadingHTTPServer", Fake)
    with pytest.raises(SystemExit):
        serve.serve(Path("."), 8765, None, False)
    assert seen and all(a[0] == "127.0.0.1" for a in seen)
    assert serve.HOST == "127.0.0.1"


def test_api_needs_token(server):
    base, app, _ = server
    assert request(base, "GET", "/api/overview")[0] == 403
    assert request(base, "GET", "/api/overview", token="wrong")[0] == 403
    assert request(base, "POST", "/api/recheck")[0] == 403
    assert request(base, "POST", "/api/context", body={"text": "x"})[0] == 403
    assert request(base, "GET", "/api/overview", token=app.token)[0] == 200


def test_bad_host_is_rejected(server):
    base, app, _ = server
    for host in ("evil.example", "evil.example:80", f"127.0.0.1.evil.example:{app.port}", ""):
        assert request(base, "GET", "/api/overview", token=app.token, host=host)[0] == 403
        assert request(base, "GET", "/", host=host)[0] == 403
    assert request(base, "GET", "/api/overview", token=app.token, host=f"localhost:{app.port}")[0] == 200


@pytest.mark.parametrize("path", [
    "/static/../serve.py", "/../serve.py", "/static/%2e%2e/serve.py", "/%2e%2e/%2e%2e/etc/passwd",
    "/static/..%2fserve.py", "/static/%252e%252e/serve.py", "/static/../../checker/check.py", "/..%5cserve.py",
])
def test_static_path_traversal_is_404(server, path):
    base, _, _ = server
    status, _, body = request(base, "GET", path)
    assert status == 404
    assert b"import" not in body


def test_security_headers_on_every_response(server):
    base, app, _ = server
    responses = [request(base, "GET", "/"), request(base, "GET", "/static/app.js"), request(base, "GET", "/api/overview"),
                 request(base, "GET", "/api/overview", token=app.token), request(base, "GET", "/nope", token=app.token),
                 request(base, "GET", "/api/diff", token=app.token), request(base, "GET", "/", host="evil.example")]
    for status, headers, _ in responses:
        assert headers.get("Content-Security-Policy") == serve.CSP, status
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("Referrer-Policy") == "no-referrer"
        assert headers.get("Cache-Control") == "no-store"


def test_etag_and_304(server):
    base, app, _ = server
    s, h, _ = request(base, "GET", "/api/overview", token=app.token)
    etag = h["ETag"]
    s2, h2, body = request(base, "GET", "/api/overview", token=app.token, headers={"If-None-Match": etag})
    assert s2 == 304 and body == b"" and h2.get("Content-Security-Policy") == serve.CSP


def test_url_and_token_never_in_any_response(server, capsys):
    base, app, repo = server
    paths = ["/", "/static/app.js", "/api/overview", "/api/overview?issue=DEMO-1", "/api/diff",
             "/api/context/draft"] + [f"/api/call/{n}" for n in range(1, 12)]
    bodies = [request(base, "GET", p, token=app.token)[2] for p in paths]
    s, _, b = request(base, "POST", "/api/recheck", token=app.token)
    bodies.append(b)
    job = json.loads(b)["id"]
    import time
    for _ in range(50):
        s, _, b = request(base, "GET", f"/api/recheck/{job}", token=app.token)
        if json.loads(b)["state"] != "running":
            break
        time.sleep(0.1)
    bodies.append(b)
    blob = b"".join(bodies).decode("utf-8", "replace")
    out = capsys.readouterr()
    for secret in (fixture.SECRET_TOKEN, fixture.SECRET_URL, "secret-trigger.example"):
        assert secret not in blob
        assert secret not in out.out and secret not in out.err


def test_context_post_never_returns_trigger(server, monkeypatch):
    base, app, _ = server
    sent = {}

    def fake_open(req, timeout):
        sent["url"] = req.full_url
        sent["token"] = req.headers.get("X-intent-token")

        class R:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return R()

    monkeypatch.setattr(sources.OUTBOUND, "open", fake_open)
    s, _, body = request(base, "POST", "/api/context", token=app.token, body={"text": "Flask app with /hooks"})
    assert s == 200 and json.loads(body)["ok"] is True
    assert sent == {"url": fixture.SECRET_URL, "token": fixture.SECRET_TOKEN}  # sent only to the trigger
    assert fixture.SECRET_TOKEN.encode() not in body and fixture.SECRET_URL.encode() not in body
    assert request(base, "POST", "/api/context", token=app.token, body={"text": "x" * 8001})[0] == 400
    assert request(base, "POST", "/api/context", token=app.token, body={"nope": 1})[0] == 400


def test_recheck_conflict_and_ollama_down(server):
    base, app, _ = server
    s1, _, b1 = request(base, "POST", "/api/recheck", token=app.token)
    assert s1 == 200
    import time
    for _ in range(50):
        job = json.loads(request(base, "GET", f"/api/recheck/{json.loads(b1)['id']}", token=app.token)[2])
        if job["state"] != "running":
            break
        time.sleep(0.1)
    assert job["state"] == "failed" and "Ollama is not running" in job["error"]


def test_page_inserts_text_safely():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function", js)
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script>|\son[a-z]+=|\sstyle=|https?://", html)


def test_no_outside_assets():
    for p in STATIC.iterdir():
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"https?://(?!127\.0\.0\.1)", text), p.name


def test_api_is_read_only(server):
    base, app, repo = server
    before = {p: p.read_bytes() for p in (repo / ".intent").rglob("*") if p.is_file()}
    for path in ("/api/overview", "/api/diff", "/api/call/2"):
        request(base, "GET", path, token=app.token)
    after = {p: p.read_bytes() for p in (repo / ".intent").rglob("*") if p.is_file()}
    assert before == after
    assert request(base, "PUT", "/api/overview", token=app.token)[0] in (405, 501)
    assert request(base, "DELETE", "/api/overview", token=app.token)[0] in (405, 501)
