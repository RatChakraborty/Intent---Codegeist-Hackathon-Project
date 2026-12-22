#!/usr/bin/env python3
"""Source: CVEfixes v1.0.8 (data CC BY 4.0), through the Hugging Face mirror hitoshura25/cvefixes.

Keeps single-file fixes in web languages whose CWE maps to a monitor category and whose diff
shows a recognizable signature of the weakness (signature lists below), so a small model can
see the problem from the diff alone. Real CVE fixes are noisy; the signature filter trades
recall for label precision.

Downloads go to ~/intent-raw (outside the repository). Writes training/data/interim/cvefixes.jsonl.

    python3 training/pipelines/src_cvefixes.py [--keep-download]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import CWE_TO_CATEGORY  # noqa: E402
from common import DATA, RAW, write_jsonl  # noqa: E402

MIRROR = "https://huggingface.co/datasets/hitoshura25/cvefixes/resolve/main/data/train-{:05d}-of-00003.parquet"
LANGS = {"Python", "JavaScript", "TypeScript", "Java", "Go", "PHP", "Ruby"}
MAX_CHANGED = 30
MIN_CHANGED = 1
MAX_DIFF_CHARS = 5000

# (side, regex): side "vuln" looks at removed lines of the fix, "fix" at added lines.
SIGNATURES = {
    "sql-injection": ("vuln", r"(?i)\b(select|insert|update|delete|where|order by)\b.*(\"\s*\.\s*\$|\+\s*[\w\]\)]|\$\{|%s['\"]|\.format\(|f[\"'].*\{|\"\s*\+|'\s*\+|#\{)"),
    "command-injection": ("vuln", r"shell\s*=\s*True|os\.system\(|\bexecSync\(|\bexec\(\s*[`'\"].*(\$\{|\+)|shell_exec\(|\bsystem\(\s*\$|\bpassthru\(|popen\(|%x\(|`[^`]*#\{"),
    "code-injection": ("vuln", r"\beval\(|new Function\(|\bexec\(\s*(compile|code|src|request)|instance_eval|create_function\("),
    "xss": ("vuln", r"innerHTML|dangerouslySetInnerHTML|\|\s*safe\b|html_safe|\braw\(|v-html|mark_safe\(|Markup\(|echo\s+\$_(GET|POST|REQUEST)|<%==|\.html\(\s*[a-z$]|\{\{\{|document\.write\("),
    "path-traversal": ("fix", r"realpath|normpath|abspath|basename\(|secure_filename|startsWith\(|startswith\(|\.\./|path\.resolve|filepath\.Clean|HasPrefix|is_relative_to|getCanonicalPath|Path\.normalize"),
    "tls-disabled": ("vuln", r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|InsecureSkipVerify|CERT_NONE|check_hostname\s*=\s*False|CURLOPT_SSL_VERIFYPEER,\s*(false|0)"),
    "weak-crypto": ("vuln", r"(?i)\bmd5\b|\bsha1\b|AES/ECB|\bDES\b|createCipher\("),
    "insecure-random": ("vuln", r"Math\.random|random\.(random|randint|choice)\(|\bmt_rand\(|\brand\(|uniqid\("),
    "unsafe-deserialization": ("vuln", r"pickle\.loads?\(|yaml\.load\((?!.*Safe)|\bunserialize\(|ObjectInputStream|Marshal\.load|YAML\.load\(|readObject\("),
    "open-redirect": ("vuln", r"redirect(_to)?\(.*(request|params|\$_GET|req\.(query|body))"),
    "hardcoded-secret": ("vuln", r"(?i)(password|passwd|secret|token|api_?key)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
    "secret-in-log": ("vuln", r"(?i)(log|logger|console)\.\w+\(.*(password|token|secret)"),
}


_DEFINITION = re.compile(r"\b(function|def|func|fn)\s+\w+\s*\(|\b(public|private|protected|static)\b.*\w+\s*\(")


def changed_lines(diff: str) -> tuple[list[str], list[str], int]:
    minus, plus, files = [], [], 0
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            files += 1
        elif line.startswith("+++") or line.startswith("---"):
            continue
        elif line.startswith("+"):
            plus.append(line[1:])
        elif line.startswith("-"):
            minus.append(line[1:])
    return minus, plus, files


def signature(category: str, minus: list[str], plus: list[str]) -> str | None:
    if category not in SIGNATURES:
        return None
    side, pattern = SIGNATURES[category]
    rx = re.compile(pattern)
    lines, other = (minus, plus) if side == "vuln" else (plus, minus)
    for line in lines:
        s = line.strip()
        if _DEFINITION.search(s) or s.startswith(("//", "#", "*", "/*")):
            continue  # a definition or comment that mentions the name is not a use
        if rx.search(s) and s not in {o.strip() for o in other}:
            return line
    return None


def download(i: int) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / f"cvefixes-{i}.parquet"
    if not path.exists():
        print(f"downloading shard {i}", file=sys.stderr)
        urllib.request.urlretrieve(MIRROR.format(i), path)
    return path


def scan(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    out = []
    cols = ["cve_id", "repo_url", "language", "cwe_id", "file_paths", "diff_with_context", "commit_message", "hash"]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=64, columns=cols):
        for r in batch.to_pylist():
            if r["language"] not in LANGS:
                continue
            category = CWE_TO_CATEGORY.get(r["cwe_id"] or "")
            diff = r["diff_with_context"] or ""
            if not category or not diff or len(diff) > MAX_DIFF_CHARS:
                continue
            minus, plus, files = changed_lines(diff)
            if files != 1 or not (MIN_CHANGED <= len(minus) + len(plus) <= MAX_CHANGED) or not minus or not plus:
                continue
            sig = signature(category, minus, plus)
            if sig is None:
                continue
            out.append({
                "cve": r["cve_id"], "repo": r["repo_url"], "lang": r["language"], "cwe": r["cwe_id"],
                "category": category, "path": (r["file_paths"] or [""])[0], "diff": diff,
                "signature_line": sig, "signature_side": SIGNATURES[category][0],
                "commit": r["hash"], "message": (r["commit_message"] or "").splitlines()[0][:200] if r["commit_message"] else "",
            })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-download", action="store_true")
    args = ap.parse_args(argv)
    rows = []
    for i in range(3):
        path = download(i)
        found = scan(path)
        print(f"shard {i}: {len(found)} rows kept", file=sys.stderr)
        rows.extend(found)
        if not args.keep_download:
            path.unlink()
    seen, uniq = set(), []
    for r in rows:
        key = (r["repo"], r["diff"])
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    write_jsonl(DATA / "interim" / "cvefixes.jsonl", uniq)
    print(f"cvefixes: {len(uniq)} rows", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
