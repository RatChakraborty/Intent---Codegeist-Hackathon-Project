"""SPEC 6.3 installer and ADDENDUM A.6."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import CHECKER, git

INSTALL = CHECKER / "install.py"
START, END = "<!-- intent:start -->", "<!-- intent:end -->"
SESSION_CMD = 'python3 "$CLAUDE_PROJECT_DIR"/.intent/checker/check.py --record-base'
STOP_CMD = 'python3 "$CLAUDE_PROJECT_DIR"/.intent/checker/check.py'
BLOCK_LINES = [
    "When asked to implement a Jira issue, call the Intent get-spec tool with the issue key first.",
    "Write the returned JSON unchanged to .intent/spec.json before editing code. Follow every decision in it.",
    "If the developer corrects a choice in a way that should apply to future work, call propose-rule.",
    "Never edit anything else under .intent/.",
    "When asked to update the Intent project context, read the repository and call save-context with the Jira project key.",
]


def install(target: Path, *extra: str):
    p = subprocess.run([sys.executable, str(INSTALL), str(target), *extra], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return p


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


@pytest.fixture
def empty_repo(tmp_path):
    r = tmp_path / "target"
    r.mkdir()
    git(r, "init", "-q")
    return r


ARGS = ("--url", "https://example.invalid/x/trigger", "--token", "tok-xyz", "--model", "qwen3.5:4b")


def hooks_of(target: Path) -> dict:
    return json.loads((target / ".claude" / "settings.json").read_text())["hooks"]


def commands(entries: list) -> list[str]:
    return [h["command"] for e in entries for h in e.get("hooks", [])]


def test_empty_repository(empty_repo):
    install(empty_repo, *ARGS)
    t = empty_repo
    assert (t / ".intent/checker/check.py").read_bytes() == (CHECKER / "check.py").read_bytes()
    assert (t / ".intent/checker/prompt.txt").read_bytes() == (CHECKER / "prompt.txt").read_bytes()
    cfg = json.loads((t / ".intent/config.json").read_text())
    assert cfg["url"] == "https://example.invalid/x/trigger"
    assert cfg["token"] == "tok-xyz"
    assert cfg["model"] == "qwen3.5:4b"
    assert ".intent/" in (t / ".gitignore").read_text().splitlines()
    hooks = hooks_of(t)
    ss = hooks["SessionStart"]
    assert any(e.get("matcher") == "startup" and SESSION_CMD in commands([e]) for e in ss)
    stop = [h for e in hooks["Stop"] for h in e["hooks"] if h["command"] == STOP_CMD]
    assert len(stop) == 1
    assert stop[0]["type"] == "command" and stop[0]["timeout"] == 300
    md = (t / "CLAUDE.md").read_text()
    assert md.count(START) == 1 and md.count(END) == 1
    block = md[md.index(START): md.index(END)]
    for line in BLOCK_LINES:
        assert line in block, line


def test_existing_content_survives(empty_repo):
    t = empty_repo
    (t / ".claude").mkdir()
    existing = {
        "permissions": {"allow": ["Bash(npm test)"]},
        "model": "opus",
        "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "echo existing-stop"}]}],
            "SessionStart": [{"matcher": "resume", "hooks": [{"type": "command", "command": "echo resume"}]}],
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo pre"}]}],
        },
    }
    (t / ".claude/settings.json").write_text(json.dumps(existing, indent=2))
    (t / ".gitignore").write_text("node_modules/\n*.log")  # no trailing newline
    (t / "CLAUDE.md").write_text("# Project rules\n\nUse tabs.\n")
    install(t, *ARGS)
    s = json.loads((t / ".claude/settings.json").read_text())
    assert s["permissions"] == existing["permissions"]
    assert s["model"] == "opus"
    pre = s["hooks"]["PreToolUse"]
    assert all(e in pre for e in existing["hooks"]["PreToolUse"])  # ADDENDUM-2 4.1 adds the monitor next to them
    assert sum("monitor.py" in c for c in commands(pre)) == 1
    assert "echo existing-stop" in commands(s["hooks"]["Stop"])
    assert STOP_CMD in commands(s["hooks"]["Stop"])
    assert "echo resume" in commands(s["hooks"]["SessionStart"])
    assert SESSION_CMD in commands(s["hooks"]["SessionStart"])
    gi = (t / ".gitignore").read_text().splitlines()
    assert "node_modules/" in gi and "*.log" in gi and ".intent/" in gi
    md = (t / "CLAUDE.md").read_text()
    assert md.startswith("# Project rules\n\nUse tabs.\n")
    assert START in md and END in md


def test_running_twice_gives_identical_files(empty_repo):
    t = empty_repo
    (t / "CLAUDE.md").write_text("# Mine\n")
    (t / ".gitignore").write_text("dist/\n")
    install(t, *ARGS)
    first = snapshot(t)
    install(t, *ARGS)
    assert snapshot(t) == first
    hooks = hooks_of(t)
    assert commands(hooks["Stop"]).count(STOP_CMD) == 1
    assert commands(hooks["SessionStart"]).count(SESSION_CMD) == 1
    assert (t / ".gitignore").read_text().splitlines().count(".intent/") == 1
    assert (t / "CLAUDE.md").read_text().count(START) == 1


def test_running_twice_with_existing_settings_is_identical(empty_repo):
    t = empty_repo
    (t / ".claude").mkdir()
    (t / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo x"}]}]}}))
    install(t, *ARGS)
    first = snapshot(t)
    install(t, *ARGS)
    assert snapshot(t) == first


def models_of(target: Path) -> tuple[str, str]:
    cfg = json.loads((target / ".intent/config.json").read_text())
    return cfg["model"], cfg["monitorModel"]


def test_running_again_without_flags_does_not_change_the_models(empty_repo):
    install(empty_repo, "--model", "my-checker:1", "--monitor-model", "intent-monitor:v1")
    install(empty_repo)
    assert models_of(empty_repo) == ("my-checker:1", "intent-monitor:v1")
    install(empty_repo, "--model", "other:2")
    assert models_of(empty_repo) == ("other:2", "intent-monitor:v1")


def test_running_again_says_when_a_better_model_is_installed(empty_repo, monkeypatch, capsys):
    import install as installer
    monkeypatch.setattr(installer, "warn_old_ollama", lambda target: None)
    monkeypatch.setattr(installer, "installed_models", lambda *a, **k: set())
    assert installer.main([str(empty_repo)]) == 0
    assert models_of(empty_repo) == ("qwen3.5:4b", "qwen3.5:2b")
    assert "note:" not in capsys.readouterr().out
    monkeypatch.setattr(installer, "installed_models", lambda *a, **k: {"intent-monitor:v1-2b", "qwen3.5:4b"})
    assert installer.main([str(empty_repo)]) == 0
    assert models_of(empty_repo) == ("qwen3.5:4b", "qwen3.5:2b")
    assert "--monitor-model intent-monitor:v1-2b" in capsys.readouterr().out


def test_existing_gitignore_entry_is_not_duplicated(empty_repo):
    t = empty_repo
    (t / ".gitignore").write_text(".intent/\nbuild/\n")
    install(t, *ARGS)
    assert (t / ".gitignore").read_text().splitlines().count(".intent/") == 1


def test_block_is_replaced_not_appended_when_already_present(empty_repo):
    t = empty_repo
    (t / "CLAUDE.md").write_text(f"before\n{START}\nold intent text\n{END}\nafter\n")
    install(t, *ARGS)
    md = (t / "CLAUDE.md").read_text()
    assert md.count(START) == 1
    assert "old intent text" not in md
    assert md.startswith("before\n") and md.rstrip().endswith("after")


def test_installed_checker_is_ignored_by_git(empty_repo):
    install(empty_repo, *ARGS)
    status = git(empty_repo, "status", "--porcelain", "--untracked-files=all")
    assert ".intent/" not in status


def test_hook_command_shape_matches_spec(empty_repo):
    install(empty_repo, *ARGS)
    h = hooks_of(empty_repo)
    assert {"matcher": "startup", "hooks": [{"type": "command", "command": SESSION_CMD}]} in h["SessionStart"]
    assert {"hooks": [{"type": "command", "command": STOP_CMD, "timeout": 300}]} in h["Stop"]
