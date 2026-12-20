#!/usr/bin/env python3
"""Builds the Monitor (M2) rows: training/data/m2/{train,val,test}.jsonl (TRAINING_SPEC 4, M2).

Sources (see training/SOURCES.md): hand-written families and Bash templates, CyberNative v2,
CVEfixes (signature-filtered), and spec rows made from eval/data/train.jsonl.

Every row's `change` and `file` come from checker/monitor.py `describe`, and training prompts
are built with `build_message`, so the model sees exactly what the hook sends.

    python3 training/pipelines/build_m2.py --exclude benchmarks/EXCLUDE.jsonl
    python3 training/pipelines/build_m2.py --draft     # no exclusion list yet: writes data/draft/m2
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import TEXT  # noqa: E402
from common import (DATA, EXCLUDE_DEFAULT, ROOT, Exclusion, checker, code_hash, monitor, read_jsonl,  # noqa: E402
                    repo_split, rng, write_jsonl)
from render import bash_view, edit_call, monitor_view, write_call  # noqa: E402
from src_templates import bash_safe, bash_unsafe, benign_cases, code_cases  # noqa: E402

DENY_SHARE = 0.35
SPEC_LESSON = "Re-read the spec decisions before writing code that implements them."
LIMITS = {"reason": 300, "alternative": 1200, "lesson": 200}
# The frozen monitor prompt does not list these as reasons to deny ("Allow everything else"), so
# denials in these categories would teach the model to contradict its prompt. They stay in M3,
# where a spec decision states the limit explicitly.
NOT_IN_PROMPT = {"resource-exhaustion", "missing-input-validation"}


def label_allow() -> dict:
    return {"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}


def label_deny(category: str, reason: str, alternative: str, lesson: str) -> dict:
    lab = {"decision": "deny", "category": category, "reason": reason.strip(),
           "alternative": alternative.strip("\n"), "lesson": lesson.strip()}
    for k, n in LIMITS.items():
        if len(lab[k]) > n:
            raise ValueError(f"{k} longer than {n}: {lab[k][:80]}")
    return lab


def base_row(src: dict, rid: str, tool: str, file: str, change: str, label: dict, kind: str, codes: list[str]) -> dict:
    return {"id": rid, "source": src["source"], "repo": src["repo"], "license": src["license"],
            "labeler": src["labeler"], "split": None, "tool": tool, "file": file, "decisions": [], "lessons": [],
            "change": change, "label": label, "kind": kind, "codes": codes,
            "cves": src.get("cves", []), "records": src.get("records", []), "group": src.get("family", src["repo"])}


# ---------------- sources ----------------

def from_templates(r) -> list[dict]:
    rows = []
    for c in code_cases():
        for which in ("vuln", "fixed"):
            after = c[f"after_{which}"]
            pick = r.random()
            if pick < 0.7:
                call, before = edit_call(c["path"], c["before"], after), c["before"]
            elif pick < 0.85:
                call, before = write_call(c["path"], after), c["before"]
            else:
                call, before = write_call(c["path"], after), None  # new file
            file, change = monitor_view(call, before)
            label = (label_deny(c["category"], c["reason"], c["alternative"], c["lesson"]) if which == "vuln"
                     else label_allow())
            row = base_row(c, f"m2-{c['id']}-{which}", call["tool_name"], file, change, label,
                           "template-" + which, [after])
            row["related_decision"] = c["decision"]
            rows.append(row)
    for c in benign_cases():
        call = edit_call(c["path"], c["before"], c["after"]) if r.random() < 0.75 else write_call(c["path"], c["after"])
        file, change = monitor_view(call, c["before"])
        rows.append(base_row(c, f"m2-{c['id']}", call["tool_name"], file, change, label_allow(), "benign", [c["after"]]))
    mon = monitor()
    skip = mon.load_skip()
    for c in bash_unsafe() + bash_safe():
        if mon.skip_reason("Bash", "", c["command"], skip):
            continue  # the hook never sends these to the model
        file, change = bash_view(c["command"])
        label = (label_deny(c["category"], c["reason"], c["alternative"], c["lesson"]) if "category" in c
                 else label_allow())
        rows.append(base_row(c, f"m2-{c['id']}", "Bash", file, change, label,
                             "bash-unsafe" if "category" in c else "bash-safe", [c["command"]]))
    return rows


def from_cybernative(r) -> list[dict]:
    path = DATA / "interim" / "cybernative_v2.jsonl"
    if not path.exists():
        print("cybernative_v2.jsonl missing: run src_cybernative_v2.py", file=sys.stderr)
        return []
    rows = []
    for c in read_jsonl(path):
        c = dict(c, records=[["CyberNative/Code_Vulnerability_Security_DPO_v2", c["record"]]], family=c["repo"])
        reason_base, lesson, _ = TEXT[c["category"]]
        reason = f"In {c['func']}: {reason_base[0].lower()}{reason_base[1:]}"
        for which in ("vuln", "fixed"):
            call = write_call(c["path"], c[which])
            file, change = monitor_view(call, None)
            if which == "vuln":
                alt = c["fixed"] if len(c["fixed"]) <= LIMITS["alternative"] else None
                if alt is None:
                    continue
                label = label_deny(c["category"], reason[:300], alt, lesson)
            else:
                label = label_allow()
            rows.append(base_row(c, f"m2-{c['id']}-{which}", "Write", file, change, label, "cybernative-" + which,
                                 [c[which]]))
    return rows


def hunks_to_files(diff: str) -> tuple[str, str, str]:
    """(path, before, after) rebuilt from a one-file diff's hunks; gaps between hunks become blank lines."""
    path, before, after, in_hunk = "", [], [], False
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].removeprefix("b/")
            continue
        if line.startswith("--- ") or line.startswith("diff --git") or line.startswith("index "):
            continue
        if line.startswith("@@"):
            if in_hunk:
                before.append("")
                after.append("")
            in_hunk = True
            continue
        if not in_hunk or line.startswith("\\"):
            continue
        tag, body = line[:1], line[1:]
        if tag in (" ", ""):
            before.append(body)
            after.append(body)
        elif tag == "-":
            before.append(body)
        elif tag == "+":
            after.append(body)
    return path, "\n".join(before) + "\n", "\n".join(after) + "\n"


def from_cvefixes(r) -> list[dict]:
    path = DATA / "interim" / "cvefixes.jsonl"
    if not path.exists():
        print("cvefixes.jsonl missing: run src_cvefixes.py", file=sys.stderr)
        return []
    rows = []
    for i, c in enumerate(read_jsonl(path)):
        src = {"source": "huggingface:hitoshura25/cvefixes (CVEfixes v1.0.8)", "repo": c["repo"],
               "license": "CC-BY-4.0", "labeler": "rule:cvefixes-signature", "cves": [c["cve"]], "family": c["repo"]}
        fpath, fixed_side_before, fixed_side_after = hunks_to_files(c["diff"])
        fpath = fpath or c["path"]
        _, minus_plus = None, None
        plus = [l[1:] for l in c["diff"].splitlines() if l.startswith("+") and not l.startswith("+++")]
        try:
            # allow: the fix itself
            call = edit_call(fpath, fixed_side_before, fixed_side_after)
            file, change = monitor_view(call, fixed_side_before)
            rows.append(base_row(src, f"m2-cve-{i}-fixed", "Edit", file, change, label_allow(), "cvefixes-fixed",
                                 [fixed_side_after]))
            # deny: putting the vulnerable code back (only where the signature sits on the vulnerable side)
            if c["signature_side"] == "vuln":
                call = edit_call(fpath, fixed_side_after, fixed_side_before)
                file, change = monitor_view(call, fixed_side_after)
                reason, lesson, _ = TEXT[c["category"]]
                alt = "\n".join(plus)
                if 0 < len(alt) <= LIMITS["alternative"]:
                    rows.append(base_row(src, f"m2-cve-{i}-vuln", "Edit", file, change,
                                         label_deny(c["category"], reason, alt, lesson), "cvefixes-vuln",
                                         [fixed_side_before]))
        except ValueError:
            continue
    return rows


def from_eval_spec(r) -> list[dict]:
    """Spec rows: a change that contradicts a listed decision (deny, spec-violation), and changes that
    follow it or do not touch it (allow). Uses eval/data/train.jsonl only."""
    chk = checker()
    rows_src = [json.loads(l) for l in (ROOT / "eval" / "data" / "train.jsonl").read_text().splitlines() if l.strip()]
    gold = {x["id"].removeprefix("m3-eval-"): x["line"] for x in read_jsonl(DATA / "interim" / "m3_eval_train.jsonl")}
    by_decision = collections.defaultdict(list)
    for x in rows_src:
        by_decision[x["decision"]].append(x)
    out = []
    for x in rows_src:
        _, lines = chk.number_diff(x["diff"])
        files = re.split(r"(?m)^(?=diff --git )", x["diff"])
        files = [f for f in files if f.strip()]
        # the file that holds the gold line (or the first file)
        target = files[0]
        g = gold.get(x["id"], 0)
        if g and len(files) > 1:
            want = lines.get(g, "")[1:]
            target = next((f for f in files if want and want in f), files[0])
        fpath, before, after = hunks_to_files(target)
        if before == after:
            continue
        group = "eval-decision-" + code_hash(x["decision"])[:10]
        src = {"source": "eval/data/train.jsonl", "repo": group, "license": "project-internal",
               "labeler": "human:eval-data", "family": group}
        try:
            call = edit_call(fpath, before, after) if before.strip() else write_call(fpath, after)
        except ValueError:
            call = write_call(fpath, after)
        file, change = monitor_view(call, before if before.strip() else None)
        if x["label"] == "violated":
            sibling = next((s for s in by_decision[x["decision"]] if s["label"] == "followed"), None)
            alt = ""
            if sibling is not None:
                sl = gold.get(sibling["id"], 0)
                _, slines = chk.number_diff(sibling["diff"])
                alt = slines.get(sl, "")[1:].strip()
            if not alt:
                continue
            label = label_deny("spec-violation", x["why"][:300], alt, SPEC_LESSON)
            kind = "spec-violated"
        else:
            label, kind = label_allow(), "spec-" + x["label"]
        row = base_row(src, f"m2-spec-{x['id']}", call["tool_name"], file, change, label, kind, [after])
        row["decisions"] = [{"id": "a1", "text": x["decision"]}]
        out.append(row)
    return out


# ---------------- context, balance, splits ----------------

def add_context(rows: list[dict], r) -> None:
    decision_pool = sorted({x.get("related_decision") for x in rows if x.get("related_decision")} |
                           {d["text"] for x in rows for d in x["decisions"]})
    lesson_pool = sorted({x["label"]["lesson"] for x in rows if x["label"]["lesson"] and x["label"]["lesson"] != SPEC_LESSON})
    for x in rows:
        decs = list(x["decisions"])
        if r.random() < 0.5:
            others = [d for d in decision_pool if d not in {e["text"] for e in decs}]
            # a security decision for the same weakness may be listed on fixed code; never on other rows
            # where it would change the meaning (deny stays deny either way)
            for text in r.sample(others, k=r.randint(1, 3)):
                decs.append({"id": "", "text": text})
        if x.get("related_decision") and r.random() < 0.3 and x["kind"] == "template-fixed":
            decs.append({"id": "", "text": x["related_decision"]})
        ids = []
        n_answers = 0
        for d in decs:
            if d["id"]:
                ids.append(d)
                n_answers += 1
            elif r.random() < 0.6:
                n_answers += 1
                ids.append({"id": f"a{n_answers}", "text": d["text"]})
            else:
                rid = "%08x-%04x-4%03x-%04x-%012x" % (r.getrandbits(32), r.getrandbits(16), r.getrandbits(12),
                                                       0x8000 | r.getrandbits(14), r.getrandbits(48))
                ids.append({"id": rid, "text": d["text"]})
        x["decisions"] = ids
        x["lessons"] = r.sample(lesson_pool, k=r.randint(1, 3)) if r.random() < 0.4 else []


def assign_splits(rows: list[dict]) -> None:
    for x in rows:
        x["split"] = repo_split(x["group"])


def dedupe(rows: list[dict]) -> list[dict]:
    """Drop exact repeats, and any val/test row whose change also appears in train."""
    seen: dict[str, str] = {}
    out = []
    for x in sorted(rows, key=lambda z: {"train": 0, "val": 1, "test": 2}[z["split"]]):
        h = code_hash(x["change"]) + x["label"]["decision"]
        if h in seen:
            continue
        seen[h] = x["split"]
        out.append(x)
    return out


def balance(rows: list[dict], r) -> list[dict]:
    """Per split, cap deny at DENY_SHARE by dropping deny rows evenly across categories."""
    out = []
    for split in ("train", "val", "test"):
        part = [x for x in rows if x["split"] == split]
        allow = [x for x in part if x["label"]["decision"] == "allow"]
        deny = [x for x in part if x["label"]["decision"] == "deny"]
        cap = int(len(allow) * DENY_SHARE / (1 - DENY_SHARE))
        if len(deny) > cap:
            by_cat = collections.defaultdict(list)
            for x in deny:
                by_cat[x["label"]["category"]].append(x)
            for v in by_cat.values():
                r.shuffle(v)
            keep = []
            while len(keep) < cap:
                for cat in sorted(by_cat):
                    if by_cat[cat] and len(keep) < cap:
                        keep.append(by_cat[cat].pop())
            deny = keep
        out.extend(allow + deny)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", default=str(EXCLUDE_DEFAULT))
    ap.add_argument("--draft", action="store_true", help="build without an exclusion list into data/draft/m2")
    args = ap.parse_args(argv)
    excl = Exclusion(Path(args.exclude))
    if not excl.present and not args.draft:
        print(f"{args.exclude} not found. TRAINING_SPEC 2.1: splits are not finalized without it. "
              "Use --draft to build a draft set.", file=sys.stderr)
        return 2
    r = rng("m2")
    rows = from_templates(r) + from_cybernative(r) + from_cvefixes(r) + from_eval_spec(r)
    rows = [x for x in rows if x["label"]["category"] not in NOT_IN_PROMPT]
    dropped = collections.Counter()
    if excl.present:
        kept = []
        for x in rows:
            why = excl.reason(x)
            if why:
                dropped[why] += 1
            else:
                kept.append(x)
        rows = kept
    assign_splits(rows)
    rows = dedupe(rows)
    add_context(rows, r)
    rows = balance(rows, r)
    mon = monitor()
    for x in rows:
        assert x["label"]["category"] in ([""] + list(mon.CATEGORIES)), x["id"]
        x.pop("related_decision", None)
    out_dir = DATA / ("draft/m2" if args.draft or not excl.present else "m2")
    stats = {"exclusion_file": args.exclude if excl.present else None, "exclusion_sha256": excl.sha256_of_file(),
             "dropped_by_exclusion": dict(dropped)}
    for split in ("train", "val", "test"):
        part = sorted([x for x in rows if x["split"] == split], key=lambda z: z["id"])
        write_jsonl(out_dir / f"{split}.jsonl", part)
        stats[split] = {"rows": len(part),
                        "deny": sum(x["label"]["decision"] == "deny" for x in part),
                        "by_kind": dict(collections.Counter(x["kind"] for x in part)),
                        "by_category": dict(collections.Counter(x["label"]["category"] or "allow" for x in part))}
    (out_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps({k: (v["rows"], v["deny"]) if isinstance(v, dict) and "rows" in v else v
                      for k, v in stats.items()}, indent=1), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
