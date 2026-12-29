#!/usr/bin/env python3
"""Installs the Intent checker into a target repository. Safe to run more than once.

    python3 checker/install.py <target-repo> [--url URL] [--token TOKEN] [--model NAME]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
START, END = "<!-- intent:start -->", "<!-- intent:end -->"

CLAUDE_BLOCK = """When asked to implement a Jira issue, call the Intent get-spec tool with the issue key first.
Write the returned JSON unchanged to .intent/spec.json before editing code. Follow every decision in it.
If the developer corrects a choice in a way that should apply to future work, call propose-rule.
Never edit anything else under .intent/.

When asked to update the Intent project context, read the repository and call save-context with the Jira project key.
Ask for the key if you do not know it. Write at most 8000 characters of plain text covering:
the stack; main endpoints or commands; data models; existing behavior such as limits, validation,
permissions, error handling and background jobs; and conventions new code is expected to follow.
State only what you saw in the code. Never include secrets, personal data or copied source."""

HOOKS = {
    "SessionStart": [{"matcher": "startup", "hooks": [{
        "type": "command",
        "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.intent/checker/check.py --record-base"}]},
        # Warns before work starts when the monitor model cannot answer (fail-closed would block every change).
        {"matcher": "startup|resume", "hooks": [{
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.intent/checker/monitor.py --session-start", "timeout": 10}]}],
    "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash", "hooks": [{
        "type": "command",
        "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.intent/checker/monitor.py", "timeout": 20}]}],
    "Stop": [{"hooks": [{
        "type": "command",
        "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.intent/checker/check.py", "timeout": 300}]}],
}


def copy_checker(target: Path) -> None:
    dest = target / ".intent" / "checker"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("check.py", "prompt.txt", "prompt.line_reason.txt", "prompt.legacy.txt",
                 "monitor.py", "monitor_prompt.txt", "monitor_skip.json"):
        shutil.copyfile(HERE / name, dest / name)


# Fine-tuned models (training/REPORT.md) are used when they are installed in the local Ollama; otherwise
# the base models, so a machine without them never blocks every call for a missing model.
CHECKER_MODELS = ("intent-checker:v1", "qwen3.5:4b")
MONITOR_MODELS = ("intent-monitor:v1-2b", "qwen3.5:2b")


def installed_models(ollama: str = "http://localhost:11434", timeout: float = 3) -> set[str]:
    """Tags in the local Ollama, or an empty set when it cannot be reached."""
    try:
        import urllib.request
        with urllib.request.urlopen(ollama.rstrip("/") + "/api/tags", timeout=timeout) as res:
            return {m.get("name", "") for m in json.loads(res.read()).get("models", [])}
    except Exception:
        return set()


def pick(preferred: tuple[str, ...], have: set[str]) -> str:
    return next((m for m in preferred if m in have), preferred[-1])


def saved_config(target: Path) -> dict:
    """The config.json of an earlier install, or {} when there is none or it cannot be read."""
    try:
        config = json.loads((target / ".intent" / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return config if isinstance(config, dict) else {}


def choose_model(flag: str | None, saved, preferred: tuple[str, ...], have: set[str], option: str) -> str:
    """The flag, then the model an earlier install saved, then the best installed one.

    Running the installer again must not undo a model someone chose, or switch to one that is not
    installed because Ollama was down at the time."""
    if flag:
        return flag
    best = pick(preferred, have)
    if not isinstance(saved, str) or not saved:
        return best
    if best != saved and best in have:
        print(f"note: using {saved} from .intent/config.json; pass {option} {best} to switch")
    return saved


def write_config(target: Path, url: str | None, token: str | None, model: str | None,
                 monitor_model: str | None = None) -> None:
    path = target / ".intent" / "config.json"
    config: dict = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                config = loaded
        except ValueError:
            print(f"warning: replacing invalid {path}", file=sys.stderr)
    for key, value in (("url", url), ("token", token), ("model", model), ("monitorModel", monitor_model)):
        if value is not None:
            config[key] = value
    config.setdefault("model", "qwen3.5:4b")
    config.setdefault("monitorModel", "qwen3.5:2b")
    config.setdefault("ollama", "http://localhost:11434")
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def update_gitignore(target: Path) -> None:
    path = target / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if any(line.strip() in (".intent/", ".intent", "/.intent/", "/.intent") for line in text.splitlines()):
        return
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + ".intent/\n", encoding="utf-8")


def merge_hooks(target: Path) -> None:
    path = target / ".claude" / "settings.json"
    settings: dict = {}
    if path.exists():
        try:
            settings = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise SystemExit(f"error: {path} is not valid JSON; fix it and run again")
        if not isinstance(settings, dict):
            raise SystemExit(f"error: {path} must hold a JSON object")
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise SystemExit(f"error: 'hooks' in {path} must be an object")
    for event, groups in HOOKS.items():
        existing = hooks.setdefault(event, [])
        if not isinstance(existing, list):
            raise SystemExit(f"error: hooks.{event} in {path} must be a list")
        present = {h.get("command") for g in existing if isinstance(g, dict)
                   for h in g.get("hooks", []) if isinstance(h, dict)}
        for group in groups:
            if not any(h["command"] in present for h in group["hooks"]):
                existing.append(json.loads(json.dumps(group)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def update_claude_md(target: Path) -> None:
    path = target / "CLAUDE.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = f"{START}\n{CLAUDE_BLOCK}\n{END}"
    start, end = text.find(START), text.find(END)
    if start != -1 and end > start:
        text = text[:start] + block + text[end + len(END):]
    else:
        if text and not text.endswith("\n"):
            text += "\n"
        text += ("\n" if text else "") + block + "\n"
    path.write_text(text, encoding="utf-8")


def warn_old_ollama(target: Path) -> None:
    """Warns on stderr when the configured Ollama is older than 0.31.2. Never fails the install."""
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("intent_check_install", HERE / "check.py")
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        config = json.loads((target / ".intent" / "config.json").read_text(encoding="utf-8"))
        warning = check.ollama_version_warning(config.get("ollama") or check.DEFAULT_OLLAMA)
    except Exception:
        return
    if warning:
        print(f"warning: {warning}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install the Intent checker into a repository.")
    parser.add_argument("target", help="path to the target repository")
    parser.add_argument("--url", help="Intent web trigger URL for uploading results")
    parser.add_argument("--token", help="INTENT_TOKEN shared with the Forge app")
    parser.add_argument("--model", help="Checker model tag (default: the one already in config.json, "
                                        "else intent-checker:v1 if installed, else qwen3.5:4b)")
    parser.add_argument("--monitor-model",
                        help="Monitor model tag (default: the one already in config.json, "
                             "else intent-monitor:v1-2b if installed, else qwen3.5:2b)")
    args = parser.parse_args(argv)

    target = Path(args.target).resolve()
    if not target.is_dir():
        parser.error(f"{target} is not a directory")
    if not (target / ".git").exists():
        print(f"warning: {target} does not look like a git repository", file=sys.stderr)

    merge_hooks(target)  # first, so an invalid settings file stops before anything is written
    copy_checker(target)
    saved = saved_config(target)
    have = installed_models() if not (args.model and args.monitor_model) else set()
    model = choose_model(args.model, saved.get("model"), CHECKER_MODELS, have, "--model")
    monitor_model = choose_model(args.monitor_model, saved.get("monitorModel"), MONITOR_MODELS, have,
                                 "--monitor-model")
    write_config(target, args.url, args.token, model, monitor_model)
    update_gitignore(target)
    update_claude_md(target)
    print(f"Intent checker installed in {target} (checker {model}, monitor {monitor_model})")
    warn_old_ollama(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
