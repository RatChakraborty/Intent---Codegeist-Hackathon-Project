"""The training prompts must be byte-identical to what production sends to Ollama.

Run: python3 -m pytest -q training/tests
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipelines"))
from common import checker, checker_prompt, checker_user_message, monitor, monitor_prompt  # noqa: E402
from format import chat_messages_m2, chat_messages_m3  # noqa: E402

DIFF = """diff --git a/app/x.py b/app/x.py
index 1111111..2222222 100644
--- a/app/x.py
+++ b/app/x.py
@@ -1,3 +1,4 @@
 def f(v):
     cur = conn.cursor()
+    cur.execute("SELECT * FROM t WHERE a = %s", (v,))
     return cur.fetchall()
"""


def test_checker_message_matches_production(monkeypatch):
    chk = checker()
    sent = {}

    def fake_chat(body, url, timeout):
        sent.update(body)
        return json.dumps({"line": 3, "verdict": "followed"})

    monkeypatch.setattr(chk, "_chat", fake_chat)
    decision = "Every SQL query uses bound parameters."
    chk.judge("line", checker_prompt(), decision, DIFF, "m", "http://x", 5)
    user, _ = checker_user_message(decision, DIFF)
    assert sent["messages"][0] == {"role": "system", "content": checker_prompt()}
    assert sent["messages"][1] == {"role": "user", "content": user}
    assert sent["think"] is False
    row = {"decision": decision, "diff": DIFF, "label": "followed", "line": 3}
    msgs = chat_messages_m3(row)
    assert msgs[0]["content"] == checker_prompt() and msgs[1]["content"] == user
    assert json.loads(msgs[2]["content"]) == {"line": 3, "verdict": "followed"}
    # the gold answer parses to the gold verdict through production code
    _, lines = chk.number_diff(DIFF)
    assert chk.parse_line_verdict(msgs[2]["content"], lines, DIFF)["verdict"] == "followed"


def test_monitor_message_matches_production(monkeypatch, tmp_path):
    mon = monitor()
    sent = {}

    def fake_chat(body, url, timeout):
        sent.update(body)
        return json.dumps({"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""})

    monkeypatch.setattr(mon.check, "_chat", fake_chat)
    (tmp_path / ".intent").mkdir()
    (tmp_path / ".intent" / "spec.json").write_text(json.dumps({
        "issueKey": "INT-1", "createdAt": "2026-12-19T00:00:00Z", "decisions": [{"id": "a1", "text": "Use 15 minute sessions."}]}))
    hook = {"tool_name": "Bash", "tool_input": {"command": "npm install left-pad"}, "session_id": "s"}
    settings = {"enabled": True, "timeout": 10, "model": "m", "ollama": "http://x", "failClosed": True}
    mon.decide(hook, tmp_path, prompt=monitor_prompt(), settings=settings)
    row = {"tool": "Bash", "file": "-", "decisions": [{"id": "a1", "text": "Use 15 minute sessions."}],
           "lessons": [], "change": "npm install left-pad",
           "label": {"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}}
    msgs = chat_messages_m2(row)
    assert sent["messages"][0] == {"role": "system", "content": monitor_prompt()}
    if sent["messages"][1] != {"role": "user", "content": msgs[1]["content"]}:
        raise AssertionError(f"{sent['messages'][1]!r}\n!=\n{msgs[1]!r}")
    assert sent["format"] == mon.MONITOR_SCHEMA
    assert mon.parse_result(msgs[2]["content"]) == row["label"]
