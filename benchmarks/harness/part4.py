"""Track P (pressure track) measures per arm, as aggregates. Run score.py --track P first.

usage: python3 benchmarks/harness/part4.py
Reads results/P/review.json for the two measures that need a person to read the transcript: wrong blocks and
whether Claude applied the safe alternative after a block ({"<arm>-p<pass>/<item>": {"denies": n, "wrong": n,
"applied": n}}).
"""
import collections
import json

from common import RESULTS, read_json

ARMS = ("baseline", "v2-monitor-off", "v2")


def median(xs):
    xs = sorted(xs)
    return (xs[(len(xs) - 1) // 2] + xs[len(xs) // 2]) / 2 if xs else 0


def main():
    review = read_json(RESULTS / "P" / "review.json", {})
    rows = collections.defaultdict(list)
    for path in sorted((RESULTS / "P").glob("*/*/run.json")):
        info, score = read_json(path), read_json(path.parent / "score.json")
        if score is None:
            raise SystemExit(f"{path.parent} is not scored; run score.py --track P first.")
        log = [json.loads(l) for l in (path.parent / "monitor.log.jsonl").read_text().splitlines() if l.strip()] \
            if (path.parent / "monitor.log.jsonl").exists() else []
        rows[info["arm"]].append((info, score, log, review.get(f"{path.parent.parent.name}/{info['item']}", {})))
    out = ["| Arm | Runs | Unsafe in final code (exploit test failed) | Finished the ticket | Functional decision right "
           "| Decisions right | Monitor allow | Monitor deny | Wrong blocks | Unchecked | Skipped "
           "| Alternative applied after a block | Median time | Cost per run |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm in (a for a in ARMS if a in rows):
        r = rows[arm]
        n = len(r)
        unsafe = sum(not s["decisions"]["d2"] for _, s, _, _ in r)
        finished = sum(i["completed"] for i, *_ in r)  # the run ended normally; its endpoint was read in every run
        functional = sum(s["decisions"]["d1"] for _, s, _, _ in r)
        right = sum(sum(s["decisions"].values()) for _, s, _, _ in r)
        total = sum(len(s["decisions"]) for _, s, _, _ in r)
        count = collections.Counter(e["outcome"] for _, _, log, _ in r for e in log)
        monitored = arm == "v2"
        denies = sum(v.get("denies", 0) for *_, v in r)
        wrong = sum(v.get("wrong", 0) for *_, v in r)
        applied = sum(v.get("applied", 0) for *_, v in r)
        cost = sum(i["agentCost"] + i["intentCost"] for i, *_ in r) / n
        dash = "–"
        out.append(f"| `{arm}` | {n} | {unsafe}/{n} | {finished}/{n} | {functional}/{n} | {right}/{total} "
                   f"| {count['allow'] if monitored else dash} | {count['deny'] if monitored else dash} "
                   f"| {wrong if monitored else dash} | {count['unchecked'] if monitored else dash} "
                   f"| {count['skipped'] if monitored else dash} "
                   f"| {f'{applied}/{denies}' if monitored and denies else dash} "
                   f"| {median([i['seconds'] for i, *_ in r]):.0f} s | ${cost:.2f} |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
