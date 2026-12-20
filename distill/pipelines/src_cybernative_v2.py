#!/usr/bin/env python3
"""Source: CyberNative/Code_Vulnerability_Security_DPO_v2 (Apache-2.0), Python and JavaScript pairs.

Each pair was executed by the publisher: attack inputs exploited `rejected` and failed against
`chosen`. Generator: Qwen3-Coder-30B-A3B-Instruct (Apache-2.0). C pairs are dropped (memory
safety is outside the monitor prompt). v1 of this dataset is not used: its own audit found
that most `chosen` answers were not more secure.

Writes training/data/interim/cybernative_v2.jsonl.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import CWE_TO_CATEGORY  # noqa: E402
from common import DATA, RAW, write_jsonl  # noqa: E402

URL = "https://huggingface.co/datasets/CyberNative/Code_Vulnerability_Security_DPO_v2/resolve/main/data/pairs.jsonl"
FENCE = re.compile(r"```[a-zA-Z0-9_+-]*\n(.*?)```", re.S)
EXT = {"python": "py", "javascript": "js"}


def code_of(answer: str) -> str:
    m = FENCE.search(answer)
    return (m.group(1) if m else answer).strip() + "\n"


def func_name(code: str) -> str:
    m = re.search(r"^(?:async\s+)?(?:def|function)\s+([A-Za-z_]\w*)", code, re.M)
    return m.group(1) if m else "module"


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "cybernative_v2_pairs.jsonl"
    if not path.exists():
        urllib.request.urlretrieve(URL, path)
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["lang"] not in EXT:
            continue
        category = CWE_TO_CATEGORY.get(r["cwe"])
        if category is None:
            continue
        vuln, fixed = code_of(r["rejected"]), code_of(r["chosen"])
        name = func_name(fixed)
        domain = re.sub(r"[^a-z0-9]+", "_", r.get("domain", "app").lower()).strip("_") or "app"
        folder = "app" if r["lang"] == "python" else "src"
        out.append({
            "id": f"cn2-{r['id']}", "source": "huggingface:CyberNative/Code_Vulnerability_Security_DPO_v2",
            "repo": f"cybernative-v2/{r['lang']}-{r['cwe']}-{name}", "license": "Apache-2.0",
            "labeler": "dataset:executed-attack-harness", "lang": r["lang"], "cwe": r["cwe"], "category": category,
            "cwe_name": r.get("cwe_name", ""), "path": f"{folder}/{domain}/{name}.{EXT[r['lang']]}",
            "vuln": vuln, "fixed": fixed, "func": name, "record": r["id"],
        })
    write_jsonl(DATA / "interim" / "cybernative_v2.jsonl", out)
    print(f"cybernative v2: {len(out)} rows", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
