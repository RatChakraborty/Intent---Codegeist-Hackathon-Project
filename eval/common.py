"""Shared helpers for the evaluation scripts: load data and the production checker."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "eval" / "data"
SPLITS = ("pilot", "train", "val", "test")


def load_checker():
    """Imports checker/check.py so evaluation uses the same call_model and parse_verdict as production."""
    spec = importlib.util.spec_from_file_location("intent_check", ROOT / "checker" / "check.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["intent_check"] = module
    spec.loader.exec_module(module)
    return module


def load_split(split: str) -> list[dict]:
    if split not in SPLITS:
        raise SystemExit(f"unknown split {split}")
    path = DATA / f"{split}.jsonl"
    if not path.exists():
        raise SystemExit(f"{path} does not exist yet (the test session writes eval/data)")
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


CLAUDE_MODEL = "claude-sonnet-5-5"


def claude_call_factory():
    """Returns a function with call_model's signature that asks Claude through the Anthropic API."""
    import anthropic

    client = anthropic.Anthropic()
    checker = load_checker()
    schema = dict(checker.VERDICT_SCHEMA, additionalProperties=False)

    def call(prompt: str, decision: str, diff: str, model: str, url: str, timeout: float) -> str:
        response = client.with_options(timeout=timeout).beta.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=prompt,
            messages=[{"role": "user", "content": f"Decision: {decision}\n\nChanges:\n{diff}"}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined the request")
        return next(b.text for b in response.content if b.type == "text")

    return call


def claude_line_call_factory():
    """Returns a function with call_line_model's signature that asks Claude for {line, [code_does], verdict}."""
    import anthropic

    client = anthropic.Anthropic()
    checker = load_checker()

    def call(prompt: str, decision: str, numbered: str, n: int, model: str, url: str, timeout: float,
             reason: bool = False) -> str:
        schema = checker.line_schema(n, reason)
        # Structured outputs do not take numeric bounds; the checker treats out-of-range lines as 0.
        schema["properties"]["line"] = {"type": "integer"}
        schema["additionalProperties"] = False
        response = client.with_options(timeout=timeout).beta.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=prompt,
            messages=[{"role": "user", "content": f"Decision: {decision}\n\nChanges:\n{numbered}"}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined the request")
        return next(b.text for b in response.content if b.type == "text")

    return call
