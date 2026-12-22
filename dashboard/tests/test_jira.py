"""Jira source (A.2.5, A.2.6) against a local stand-in for the Jira REST API."""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import sources

TRACE = {"v": 1, "issueKey": "DEMO-1", "updatedAt": "2026-12-20T10:00:00Z",
         "context": {"updatedAt": "2026-12-19T09:00:00Z", "source": "person", "text": "A webhook service."},
         "gaps": {"at": "2026-12-20T09:59:00Z", "model": "claude-sonnet-5-5",
                  "questions": [{"question": "TLS?", "options": ["Keep it on", "Turn it off"], "why": "cert",
                                 "recommended": 0}],
                  "appliedRules": [{"id": "b1", "text": "Deny by default", "source": "baseline"}]},
         "spec": {"createdAt": "2026-12-20T11:00:00Z",
                  "answers": [{"question": "TLS?", "answer": "Keep it on", "confirmed": True}],
                  "ruleIds": ["b1"], "decisions": []},
         "feedback": None}
ISSUE = {"key": "DEMO-1", "fields": {
    "summary": "Send task updates to a webhook", "status": {"name": "In Progress"}, "issuetype": {"name": "Task"},
    "project": {"key": "DEMO"}, "reporter": {"displayName": "Ratul"}, "created": "2026-12-18T10:00:00.000+0000",
    "description": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "POST it."}]}]}}}
SEEN = []


class FakeJira(BaseHTTPRequestHandler):
    trace_status = 200

    def do_GET(self):
        SEEN.append((self.path, self.headers.get("Authorization")))
        if self.path.endswith("/properties/intent-trace"):
            if FakeJira.trace_status != 200:
                self.send_response(FakeJira.trace_status); self.end_headers(); return
            body = {"key": "intent-trace", "value": TRACE}
        elif self.path.startswith("/rest/api/3/issue/DEMO-1?"):
            body = ISSUE
        else:
            self.send_response(404); self.end_headers(); return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture()
def jira(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), FakeJira)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("JIRA_SITE", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setenv("JIRA_EMAIL", "me@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-token-xyz")
    SEEN.clear()
    yield
    srv.shutdown(); srv.server_close()


def test_overview_from_jira(repo, jira):
    FakeJira.trace_status = 200
    o = sources.Repo(repo).overview(None)
    assert o["issue"]["source"] == "jira" and o["issue"]["status"] == "In Progress"
    assert o["issue"]["description"] == "POST it." and o["issue"]["reporter"] == "Ratul"
    assert o["gaps"]["questions"][0]["recommended"] == 0 and o["answers"][0]["confirmed"] is True
    assert o["context"]["text"] == "A webhook service."
    assert o["specDrift"] == {"jira": "2026-12-20T11:00:00Z", "local": "2026-12-20T10:00:00Z", "newer": "jira"}
    assert o["models"]["asker"] == "claude-sonnet-5-5"
    auth = "Basic " + base64.b64encode(b"me@example.com:jira-token-xyz").decode()
    assert all(a == auth for _, a in SEEN)
    assert "jira-token-xyz" not in json.dumps(o)


def test_trace_404_is_not_an_error(repo, jira):
    FakeJira.trace_status = 404
    r = sources.Repo(repo)
    o = r.overview(None)
    assert o["gaps"] is None and o["jiraNote"] is None and o["issue"]["source"] == "jira"
    before = len(SEEN)
    r.overview(None)
    assert len(SEEN) == before  # cached
