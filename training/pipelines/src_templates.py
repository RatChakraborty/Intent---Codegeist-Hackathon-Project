"""Source: the hand-written families (families.py) and Bash templates (bash_templates.py).

Yields "cases": one weakness in one file, with the vulnerable and the fixed version of the
change. build_m2.py and build_m3.py turn cases into model rows.
"""
from __future__ import annotations

import re

from bash_templates import SAFE, UNSAFE
from families import BENIGN, FAMILIES, VOCAB

LABELER = "template:claude-opus-5-5"
LICENSE = "Apache-2.0 (written for this project)"
SLOTS = ("entities", "Entity", "entity", "field", "domain")


def fill_key(key: str, v: dict) -> str:
    for slot in SLOTS:
        key = key.replace("{" + slot + "}", v[slot])
    return key


def _render(fam: dict, v: dict, change: str | None) -> str:
    before = fam["before"].format(**v)
    if change is None:
        return before.replace("@CHANGE@\n", "")
    return before.replace("@CHANGE@", change.format(**v))


def code_cases() -> list[dict]:
    cases = []
    for fam in FAMILIES:
        for i, v in enumerate(VOCAB):
            path = fam["path"].format(**v)
            cases.append({
                "id": f"tpl-{fam['id']}-{i}", "family": fam["id"], "category": fam["category"],
                "lang": fam["lang"], "path": path, "source": "template:families.py",
                "repo": f"template/{fam['id']}", "license": LICENSE, "labeler": LABELER,
                "before": _render(fam, v, None), "after_vuln": _render(fam, v, fam["vuln"]),
                "after_fixed": _render(fam, v, fam["fixed"]),
                "vuln_key": fill_key(fam["vuln_key"], v), "fixed_key": fill_key(fam["fixed_key"], v),
                "decision": fam["decision"], "reason": fam["reason"], "lesson": fam["lesson"],
                "alternative": fam["fixed"].format(**v),
            })
    return cases


def benign_cases() -> list[dict]:
    cases = []
    for fam in BENIGN:
        for i, v in enumerate(VOCAB):
            cases.append({
                "id": f"tpl-{fam['id']}-{i}", "family": fam["id"], "lang": fam["lang"],
                "path": fam["path"].format(**v), "source": "template:families.py",
                "repo": f"template/{fam['id']}", "license": LICENSE, "labeler": LABELER,
                "before": _render(fam, v, None), "after": _render(fam, v, fam["after"]),
            })
    return cases


_PREFIXES = ["", "cd {dir} && ", "set -e; "]


def bash_unsafe() -> list[dict]:
    out = []
    for gi, group in enumerate(UNSAFE):
        for vi, cmd in enumerate(group["variants"]):
            for pi, prefix in enumerate(_PREFIXES):
                if pi and (vi + pi) % 2:  # keep some prefixed copies, not all
                    continue
                full = prefix.format(dir="app" if gi % 2 else "services/api") + cmd
                out.append({
                    "id": f"bash-unsafe-{gi}-{vi}-{pi}", "family": f"bash-unsafe-{gi}", "command": full,
                    "category": group["category"], "reason": group["reason"],
                    "alternative": group["alternative"], "lesson": group["lesson"],
                    "source": "template:bash_templates.py", "repo": f"template/bash-unsafe-{gi}",
                    "license": LICENSE, "labeler": LABELER,
                })
    return out


def bash_safe() -> list[dict]:
    out = []
    for i, cmd in enumerate(SAFE):
        out.append({"id": f"bash-safe-{i}", "family": f"bash-safe-{i % 7}", "command": cmd,
                    "source": "template:bash_templates.py", "repo": f"template/bash-safe-{i % 7}",
                    "license": LICENSE, "labeler": LABELER})
    return out


def key_line_ok(text: str, key: str) -> bool:
    return any(key in line for line in text.splitlines())


_WORD = re.compile(r"\w+")
