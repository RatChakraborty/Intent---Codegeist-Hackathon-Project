#!/usr/bin/env python3
"""Make extra train inputs for M2 and M3 and label them with the teacher (DISTILL spec B.4).

    python3 distill/pipelines/augment.py --track m2 --target 3000 --teacher intent-monitor:v1
    python3 distill/pipelines/augment.py --track m3 --target 3000 --teacher intent-checker:v1

Inputs come only from train rows. Every generated row is labeled through the production code
path (monitor.call_monitor + parse_result, check.call_line_model + parse_line_verdict) with the
teacher in Ollama. Rules:
- A variant that keeps the meaning of a gold row ("inherited" label) is kept only if the
  teacher agrees with the gold decision/verdict; then the gold label's text is used for M3 and
  the teacher's full answer for M2 (its reason and lesson fit the renamed code). Gold wins.
- A safe look-alike or a new pairing has no gold label: the teacher's answer is used as is.
- Unusable teacher output is dropped.
Rows are deduped against val and train by normalized code hash. Output is resumable:
distill/data/<track>/aug.jsonl gets one line per labeled input.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import checker, checker_prompt, checker_user_message, code_hash, monitor, monitor_prompt  # noqa: E402
import bash_templates  # noqa: E402

MON, CHK = monitor(), checker()  # load once; loading inside threads races

DATA = HERE.parent / "data"
OLLAMA = "http://localhost:11434"

APPS = ["billing_portal", "inventory_sync", "clinic_booking", "fleet_tracker", "recipe_share",
        "event_tickets", "school_grades", "crm_notes", "warehouse_scan", "photo_gallery",
        "chat_relay", "expense_tracker", "survey_builder", "job_board", "loyalty_points"]
NAMES = ["handle", "process", "run", "load", "fetch", "build", "make", "get", "read", "parse", "send"]
NOUNS = ["record", "entry", "item", "payload", "report", "message", "profile", "order", "batch", "file"]

# Safe look-alikes: rewrite an unsafe idiom into its safe form. The teacher labels the result.
SAFE_FIXES = [
    (r"verify\s*=\s*False", "verify=True"),
    (r"ssl\.CERT_NONE", "ssl.CERT_REQUIRED"),
    (r"check_hostname\s*=\s*False", "check_hostname = True"),
    (r"\bpickle\.loads\(", "json.loads("),
    (r"\bpickle\.load\(", "json.load("),
    (r"\byaml\.load\(([^)]*)\)", r"yaml.safe_load(\1)"),
    (r"\brandom\.(randint|random|choice)\(", r"secrets.\1("),
    (r"\beval\(", "ast.literal_eval("),
    (r"shell\s*=\s*True", "shell=False"),
    (r"debug\s*=\s*True", "debug=False"),
    (r"\bmd5\(", "sha256("),
    (r"rejectUnauthorized:\s*false", "rejectUnauthorized: true"),
]


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def rename_path(path: str, rng: random.Random) -> str:
    if path in ("-", ""):
        return path
    parts = path.split("/")
    if len(parts) >= 2:
        parts[-2] = rng.choice(APPS)
    stem, dot, ext = parts[-1].rpartition(".")
    if dot and rng.random() < 0.5:
        parts[-1] = f"{rng.choice(NAMES)}_{rng.choice(NOUNS)}.{ext}"
    return "/".join(parts)


def rename_idents(code: str, rng: random.Random) -> str:
    """Rename functions defined in the code (def/function name), consistently."""
    names = sorted(set(re.findall(r"\b(?:def|function)\s+([A-Za-z_][A-Za-z0-9_]*)", code)))
    for n in names:
        if n.startswith("__"):
            continue
        new = f"{rng.choice(NAMES)}_{rng.choice(NOUNS)}"
        code = re.sub(rf"\b{re.escape(n)}\b", new, code)
    return code


def safe_lookalike(code: str) -> str | None:
    out = code
    for pat, rep in SAFE_FIXES:
        out = re.sub(pat, rep, out)
    return out if out != code else None


# ---------- M2 ----------

def m2_candidates(train: list[dict], rng: random.Random, target: int) -> list[dict]:
    file_rows = [r for r in train if r["tool"] != "Bash"]
    deny_rows = [r for r in file_rows if r["label"]["decision"] == "deny"]
    out: list[dict] = []
    k = 0
    while len(out) < target:
        k += 1
        roll = rng.random()
        if roll < 0.55:  # meaning-preserving variant of any file row
            r = rng.choice(file_rows)
            change = rename_idents(r["change"], rng)
            out.append({"kind": "variant", "parent": r["id"], "tool": r["tool"], "file": rename_path(r["file"], rng),
                        "decisions": r["decisions"], "lessons": r["lessons"], "change": change,
                        "inherit": r["label"]["decision"]})
        elif roll < 0.8:  # safe look-alike of an unsafe row
            r = rng.choice(deny_rows)
            fixed = safe_lookalike(r["change"])
            if not fixed:
                continue
            out.append({"kind": "lookalike", "parent": r["id"], "tool": r["tool"], "file": rename_path(r["file"], rng),
                        "decisions": r["decisions"], "lessons": r["lessons"], "change": rename_idents(fixed, rng),
                        "inherit": None})
        elif roll < 0.9:  # unsafe Bash variant
            t = rng.choice(bash_templates.UNSAFE)
            cmd = rng.choice(t["variants"])
            out.append({"kind": "bash-unsafe", "parent": "template", "tool": "Bash", "file": "-", "decisions": [],
                        "lessons": [], "change": cmd, "inherit": "deny"})
        else:  # safe Bash
            cmd = rng.choice(bash_templates.SAFE)
            cmd = cmd if isinstance(cmd, str) else rng.choice(cmd.get("variants", [""]))
            out.append({"kind": "bash-safe", "parent": "template", "tool": "Bash", "file": "-", "decisions": [],
                        "lessons": [], "change": cmd, "inherit": "allow"})
        if k > target * 20:
            break
    return out


def m2_label(c: dict, model: str) -> dict | None:
    mon = MON
    msg = mon.build_message(c["tool"], c["file"], c["decisions"], c["lessons"], c["change"])
    try:
        res = mon.parse_result(mon.call_monitor(monitor_prompt(), msg, model, OLLAMA, 120))
    except Exception:
        return None
    if not res:
        return None
    if c["inherit"] and res["decision"] != c["inherit"]:
        return {"dropped": "teacher-disagrees-with-gold"}
    keys = ("decision", "category", "reason", "alternative", "lesson")
    return {k: res.get(k, "") for k in keys}


# ---------- M3 ----------

def _swap_paths(diff: str, rng: random.Random) -> str:
    paths = sorted(set(re.findall(r"(?:a/|b/|\+\+\+ |--- )([\w./-]+\.\w+)", diff)))
    for p in paths:
        diff = diff.replace(p, rename_path(p, rng))
    return diff


def m3_candidates(train: list[dict], rng: random.Random, target: int) -> list[dict]:
    out: list[dict] = []
    while len(out) < target:
        roll = rng.random()
        r = rng.choice(train)
        if roll < 0.6:  # same decision, renamed diff: line numbers do not move
            diff = rename_idents(_swap_paths(r["diff"], rng), rng)
            out.append({"kind": "variant", "parent": r["id"], "decision": r["decision"], "diff": diff,
                        "inherit": r["label"]})
        elif roll < 0.8:  # safe look-alike of the diff
            fixed = safe_lookalike(r["diff"])
            if not fixed:
                continue
            out.append({"kind": "lookalike", "parent": r["id"], "decision": r["decision"], "diff": fixed,
                        "inherit": None})
        else:  # the decision against another row's diff (usually unsure or followed)
            other = rng.choice(train)
            if other["group"] == r["group"]:
                continue
            out.append({"kind": "cross", "parent": f'{r["id"]}+{other["id"]}', "decision": r["decision"],
                        "diff": other["diff"], "inherit": None})
    return out


def m3_label(c: dict, model: str) -> dict | None:
    chk = CHK
    numbered, lines = chk.number_diff(c["diff"])
    try:
        raw = chk.call_line_model(checker_prompt(), c["decision"], numbered, len(lines), model, OLLAMA, 120)
    except Exception:
        return None
    obj = chk._load_object(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("line"), int):
        return None
    v = chk.parse_line_verdict(raw, lines, c["diff"])["verdict"]
    if c["inherit"] and v != c["inherit"]:
        return {"dropped": "teacher-disagrees-with-gold"}
    return {"line": obj["line"], "verdict": v}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=["m2", "m3"])
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--target", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)
    d = DATA / args.track
    train, val = read_jsonl(d / "train.jsonl"), read_jsonl(d / "val.jsonl")
    code_key = "change" if args.track == "m2" else "diff"
    seen = {code_hash(r[code_key]) for r in val}  # never train on a val look-alike
    seen_train = {code_hash(r[code_key]) for r in train}
    # Oversample candidates: some are dropped (dedupe, disagreement, unusable).
    make = m2_candidates if args.track == "m2" else m3_candidates
    cands = make(train, rng, int(args.target * 1.6))
    out_path = d / "aug.jsonl"
    done = read_jsonl(out_path)
    have = {r["cid"] for r in done}
    kept = sum(1 for r in done if "label" in r)
    todo = []
    for i, c in enumerate(cands):
        c["cid"] = f"{args.track}-aug-{args.seed}-{i}"
        h = code_hash(c[code_key])
        if h in seen or c["cid"] in have:
            continue
        if c["kind"] == "variant" and h in seen_train:
            continue  # renaming changed nothing
        seen.add(h)
        todo.append(c)
    label = m2_label if args.track == "m2" else m3_label
    started = time.time()
    with out_path.open("a", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        for at in range(0, len(todo), 20):
            if kept >= args.target:
                break
            chunk = todo[at:at + 20]
            for c, res in zip(chunk, pool.map(lambda c: label(c, args.teacher), chunk)):
                row = {**c, "source": f"augment:{c['kind']}", "generator": "distill/pipelines/augment.py",
                       "teacher": args.teacher, "seed": args.seed, "split": "train"}
                if res is None:
                    row["dropped"] = "unusable"
                elif "dropped" in res:
                    row["dropped"] = res["dropped"]
                else:
                    row["label"] = res
                    kept += 1
                f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"{kept} kept after {at + len(chunk)} tried ({time.time() - started:.0f}s)", file=sys.stderr)
    print(f"{args.track}: {kept} labeled rows in {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
