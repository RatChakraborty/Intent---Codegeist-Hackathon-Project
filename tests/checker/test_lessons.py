"""ADDENDUM-2 section 4.5: lessons at SessionStart and their upload at Stop."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from conftest import CHECKER, Stub, free_port

pytest.importorskip("monitor", reason="checker/monitor.py is not built yet")

HEADING = "Lessons from earlier Intent checks in this repository"


def row(i, issue="INT-1", **over):
    return {"ts": "2026-12-19T10:00:00Z", "issueKey": issue, "tool": "Write", "file": "app.py", "category": "xss",
            "reason": f"Reason {i}.", "lesson": f"Lesson number {i}.", "sessionId": "s1", **over}


def put_lessons(repo, rows):
    repo.write(".intent/lessons.jsonl", "".join(json.dumps(r) + "\n" for r in rows))


def run_check(repo, *args, url=""):
    repo.write(".intent/config.json", json.dumps({"url": url, "token": "tok"}))
    env = {k: v for k, v in os.environ.items() if not k.startswith("INTENT_")}
    env.update(INTENT_OLLAMA=f"http://127.0.0.1:{free_port()}", CLAUDE_PROJECT_DIR=str(repo.path))
    stdin = json.dumps({"session_id": "s1", "hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(repo.path)})
    r = subprocess.run([sys.executable, str(CHECKER / "check.py"), *args], cwd=repo.path, env=env, input=stdin,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r


def uploads(stub):
    return [r["body"] for r in stub.requests if isinstance(r["body"], dict) and r["body"].get("kind") == "lessons"]


def texts(bodies):
    return [entry["lesson"] for body in bodies for entry in body["lessons"]]


# ---------------------------------------------------------------- SessionStart
def test_session_start_adds_recent_distinct_lessons(repo):
    put_lessons(repo, [row(i) for i in range(14)] + [row(13)])
    out = json.loads(run_check(repo, "--record-base").stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "SessionStart"
    context = out["additionalContext"]
    assert context.startswith(HEADING)
    assert [i for i in range(14) if f"Lesson number {i}." in context] == list(range(4, 14))
    assert context.count("Lesson number 13.") == 1


def test_session_start_without_lessons_prints_nothing_and_records_the_base(repo):
    assert run_check(repo, "--record-base").stdout == ""
    assert (repo.path / ".intent" / "base").read_text().strip() == repo.head()


def test_damaged_lessons_file_does_not_block_a_session(repo):
    repo.write(".intent/lessons.jsonl", "not json\n[1]\n" + json.dumps(row(1)) + "\n" + '{"lesson": 5}\n')
    assert "Lesson number 1." in run_check(repo, "--record-base").stdout


# ---------------------------------------------------------------- upload at Stop
def test_upload_body(repo, upload_stub):
    put_lessons(repo, [row(1)])
    run_check(repo, url=upload_stub.url)
    assert uploads(upload_stub) == [{"kind": "lessons", "issueKey": "INT-1", "lessons": [
        {"category": "xss", "reason": "Reason 1.", "lesson": "Lesson number 1."}]}]
    assert upload_stub.requests[0]["headers"]["x-intent-token"] == "tok"


def test_secrets_in_a_lesson_are_redacted_before_upload(repo, upload_stub):
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    put_lessons(repo, [row(1, reason=f"The key {key} is in the code.", lesson=f"Never hardcode {key}.")])
    run_check(repo, url=upload_stub.url)
    [body] = uploads(upload_stub)
    assert body["lessons"] == [{"category": "xss", "reason": "The key [redacted] is in the code.",
                                "lesson": "Never hardcode [redacted]."}]


def test_uploads_hold_at_most_ten_lessons(repo, upload_stub):
    put_lessons(repo, [row(i) for i in range(23)])
    run_check(repo, url=upload_stub.url)
    bodies = uploads(upload_stub)
    assert max(len(b["lessons"]) for b in bodies) <= 10
    assert sorted(texts(bodies)) == sorted(f"Lesson number {i}." for i in range(23))


def test_each_upload_names_the_issue_its_lessons_came_from(repo, upload_stub):
    put_lessons(repo, [row(1, "INT-1"), row(2, "INT-2"), row(3, "INT-1")])
    run_check(repo, url=upload_stub.url)
    got = {(b["issueKey"], entry["lesson"]) for b in uploads(upload_stub) for entry in b["lessons"]}
    assert got == {("INT-1", "Lesson number 1."), ("INT-2", "Lesson number 2."), ("INT-1", "Lesson number 3.")}


def test_only_new_lessons_are_sent_at_the_next_stop(repo, upload_stub):
    put_lessons(repo, [row(1)])
    run_check(repo, url=upload_stub.url)
    run_check(repo, url=upload_stub.url)
    assert texts(uploads(upload_stub)) == ["Lesson number 1."]
    put_lessons(repo, [row(1), row(2)])
    run_check(repo, url=upload_stub.url)
    assert texts(uploads(upload_stub)) == ["Lesson number 1.", "Lesson number 2."]


def test_failed_upload_is_tried_again(repo):
    put_lessons(repo, [row(1)])
    status = [500]
    stub = Stub(lambda path, headers, body: (status[0], {}))
    try:
        run_check(repo, url=stub.url)
        before = len(uploads(stub))
        status[0] = 200
        run_check(repo, url=stub.url)
        assert len(uploads(stub)) == before + 1
    finally:
        stub.close()


def test_a_batch_that_arrived_is_not_sent_again_when_a_later_one_fails(repo):
    """4.5: Stop uploads lessons not yet sent."""
    put_lessons(repo, [row(i) for i in range(12)])
    accepted, broken = [], [True]

    def respond(path, headers, body):
        if broken[0] and accepted:
            return 500, {}
        accepted.extend(entry["lesson"] for entry in body["lessons"])
        return 200, {"ok": True}

    stub = Stub(respond)
    try:
        run_check(repo, url=stub.url)
        broken[0] = False
        run_check(repo, url=stub.url)
    finally:
        stub.close()
    assert sorted(accepted) == sorted(f"Lesson number {i}." for i in range(12))


@pytest.mark.parametrize("status", [400, 404])
def test_a_rejected_batch_does_not_hold_back_later_lessons(repo, status):
    put_lessons(repo, [row(1, "OLD-1"), row(2, "INT-2")])
    stub = Stub(lambda path, headers, body: (status if body["issueKey"] == "OLD-1" else 200, {}))
    try:
        run_check(repo, url=stub.url)
        assert texts(uploads(stub)) == ["Lesson number 1.", "Lesson number 2."]
        run_check(repo, url=stub.url)
        assert len(uploads(stub)) == 2  # nothing is sent twice
    finally:
        stub.close()


def test_lessons_wait_when_every_batch_is_rejected(repo):
    """A wrong web trigger URL answers 404 for everything. The lessons are sent once it is fixed."""
    put_lessons(repo, [row(1, "INT-1"), row(2, "INT-2")])
    status = [404]
    stub = Stub(lambda path, headers, body: (status[0], {}))
    try:
        run_check(repo, url=stub.url)
        status[0] = 200
        stub.requests.clear()
        run_check(repo, url=stub.url)
        assert texts(uploads(stub)) == ["Lesson number 1.", "Lesson number 2."]
    finally:
        stub.close()


def test_nothing_is_sent_without_a_web_trigger_url(repo):
    put_lessons(repo, [row(1)])
    assert run_check(repo).stdout == ""
