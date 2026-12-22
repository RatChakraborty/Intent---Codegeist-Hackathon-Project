"""Shared helpers for the training pipelines (TRAINING_SPEC sections 2 and 4).

Everything that must match production is imported from checker/check.py and checker/monitor.py,
never copied: the monitor user message, the checker's numbered diff, schemas and categories.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / "training"
DATA = TRAINING / "data"
RAW = Path.home() / "intent-raw"  # downloads live outside the repository; never committed
EXCLUDE_DEFAULT = ROOT / "benchmarks" / "EXCLUDE.jsonl"
SPLIT_SEED = 20261219
REQUIRED_FIELDS = ("id", "source", "repo", "license", "labeler", "split")


def _load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def checker():
    """checker/check.py, loaded the same way eval/common.py loads it."""
    return _load("intent_check", ROOT / "checker" / "check.py")


def monitor():
    """checker/monitor.py. It imports `check` from its own folder, so that folder goes on sys.path."""
    sys.path.insert(0, str(ROOT / "checker"))
    return _load("intent_monitor", ROOT / "checker" / "monitor.py")


# ---------- prompts and messages exactly as production sends them ----------

def checker_prompt() -> str:
    return (ROOT / "checker" / "prompt.txt").read_text(encoding="utf-8")


def monitor_prompt() -> str:
    return (ROOT / "checker" / "monitor_prompt.txt").read_text(encoding="utf-8")


def checker_user_message(decision: str, diff: str) -> tuple[str, dict[int, str]]:
    """The user message of checker.call_line_model in line mode, built from the same functions.

    tests/test_messages.py checks this against what call_line_model really sends to Ollama.
    """
    chk = checker()
    numbered, lines = chk.number_diff(diff)
    schema = chk.line_schema(len(lines), False)
    user = (f"Decision: {decision}\n\nChanges:\n{numbered}\n\n"
            f"Answer as JSON matching: {json.dumps(schema)}")
    return user, lines


def checker_answer(line: int, verdict: str) -> str:
    return json.dumps({"line": int(line), "verdict": verdict})


def monitor_answer(label: dict) -> str:
    keys = ("decision", "category", "reason", "alternative", "lesson")
    return json.dumps({k: label[k] for k in keys})


# ---------- normalization, hashing, exclusion ----------

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"(?m)(?:^|\s)(?://|#|--).*$")
_TRIPLE = re.compile(r'(?s)("""|\'\'\').*?\1')


def normalize_code(code: str) -> str:
    """TRAINING_SPEC 2.1: strip comments and all whitespace before hashing.

    Diff markers are dropped first, so a diff and the code it adds hash alike.
    """
    lines = []
    for line in code.splitlines():
        if line.startswith(("+++", "---", "@@", "diff --git", "index ")):
            continue
        if line[:1] in "+- ":
            line = line[1:]
        lines.append(line)
    text = "\n".join(lines)
    text = _BLOCK_COMMENT.sub("", text)
    text = _TRIPLE.sub("", text)
    text = _LINE_COMMENT.sub("", text)
    return re.sub(r"\s+", "", text)


def code_hash(code: str) -> str:
    return hashlib.sha256(normalize_code(code).encode("utf-8")).hexdigest()


def norm_repo(value: str) -> str:
    v = (value or "").strip().lower()
    v = re.sub(r"^https?://", "", v)
    v = re.sub(r"\.git$", "", v).rstrip("/")
    return v


class Exclusion:
    """benchmarks/EXCLUDE.jsonl (TRAINING_SPEC 2.1). Missing file means nothing can be finalized."""

    def __init__(self, path: Path | None):
        self.path = path
        self.present = bool(path and path.exists())
        self.repos: set[str] = set()
        self.issues: set[str] = set()
        self.cves: set[str] = set()
        self.records: set[tuple[str, str]] = set()
        self.hashes: set[str] = set()
        self.lines = 0
        if not self.present:
            return
        for raw in path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            obj = json.loads(raw)
            self.lines += 1
            kind, value = obj.get("type"), str(obj.get("value", "")).strip()
            if kind == "repo":
                self.repos.add(norm_repo(value))
            elif kind == "issue":
                self.issues.add(value.upper())
            elif kind == "cve":
                self.cves.add(value.upper())
            elif kind == "record":
                self.records.add((str(obj.get("dataset", "")), value))
            elif kind == "sha256":
                self.hashes.add(value.lower())
            else:
                raise ValueError(f"unknown exclusion type {kind!r} in {path}")

    def sha256_of_file(self) -> str | None:
        return hashlib.sha256(self.path.read_bytes()).hexdigest() if self.present else None

    def reason(self, row: dict) -> str | None:
        """Why a row is excluded, or None. `codes` holds every code text the row shows."""
        if norm_repo(row.get("repo", "")) in self.repos:
            return "repo"
        for cve in row.get("cves", []):
            if cve.upper() in self.cves:
                return "cve"
        for issue in row.get("issues", []):
            if issue.upper() in self.issues:
                return "issue"
        for ds, rid in row.get("records", []):
            if (ds, rid) in self.records:
                return "record"
        for code in row.get("codes", []):
            if code and code_hash(code) in self.hashes:
                return "sha256"
        return None


# ---------- splits ----------

def repo_split(repo: str, seed: int = SPLIT_SEED) -> str:
    """80/10/10 by repository, stable across runs and machines."""
    h = int(hashlib.sha256(f"{seed}:{norm_repo(repo)}".encode()).hexdigest(), 16) % 100
    return "train" if h < 80 else ("val" if h < 90 else "test")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def rng(name: str) -> random.Random:
    return random.Random(f"{SPLIT_SEED}:{name}")
