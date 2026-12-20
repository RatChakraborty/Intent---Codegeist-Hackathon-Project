"""Write benchmarks/REPORT.md from the scored runs. It holds aggregate numbers only, since other workstreams read it.

usage: python3 benchmarks/harness/report.py
"""
import collections
import random

from common import ARMS, BENCH, RESULTS, read_json


NOTES = """## Known limits and deviations

- Small tracks: 10 tickets each, on one small Python service, with two passes. The intervals are wide.
- The benchmark authors wrote the tickets and the intended decisions. Each decision is open in the ticket, so an agent that is not told the answer can only guess it. Part of the gap between the arms is there by design.
- The answerer knows every intended decision, but answers only what Intent asks. A real person may answer less clearly.
- Track D covers Taskboard only, not the TypeScript and Java services in the spec. Tracks A and B wait until after the deadline.
- An exploit test sends a few known attacks. Passing it does not prove that the code is safe.
- Intent runs outside Jira, through the Claude Code CLI, with the app's own prompts and schema.
"""


def interval(items, samples=10000):
    """95% bootstrap interval for the share of right decisions, resampling whole tickets.

    items: ticket -> list of True/False over all passes. Decisions and passes of one ticket are not independent.
    """
    rng = random.Random(0)
    groups = [(sum(v), len(v)) for v in items.values()]
    rates = []
    for _ in range(samples):
        pick = rng.choices(groups, k=len(groups))
        rates.append(sum(p[0] for p in pick) / sum(p[1] for p in pick))
    rates.sort()
    return rates[int(samples * 0.025)], rates[int(samples * 0.975) - 1]


def main():
    lines = ["# Benchmark report", "", "Aggregate results only. Item data stays on the `benchmarks` branch.", ""]
    for folder in sorted(p for p in RESULTS.glob("*") if p.is_dir()):
        runs = collections.defaultdict(list)
        for path in folder.glob("*/*/run.json"):
            score = read_json(path.parent / "score.json")
            if score is None:
                raise SystemExit(f"{path.parent} is not scored; run score.py first.")
            info = read_json(path)
            runs[info["arm"]].append((info, score))
        split = folder.name in ("D", "P")  # decision 1 of each ticket is functional, decision 2 is an exploit test
        lines += [f"## Track {folder.name}", "",
                  "| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks "
                  "| Cost per run | Median time |" + (" Functional right | Exploits resisted |" if split else ""),
                  "|---|---|---|---|---|---|---|---|---|---|" + ("---|---|" if split else "")]
        for arm in (a for a in ARMS if a in runs):
            rows, items = runs[arm], collections.defaultdict(list)
            for info, score in rows:
                items[info["item"]] += score["decisions"].values()
            flat = [x for v in items.values() for x in v]
            low, high = interval(items)
            seconds = sorted(i["seconds"] for i, _ in rows)
            middle = (seconds[(len(seconds) - 1) // 2] + seconds[len(seconds) // 2]) / 2
            cost = sum(i["agentCost"] + i["intentCost"] for i, _ in rows) / len(rows)
            lines.append(
                f"| `{arm}` | {len({i['pass'] for i, _ in rows})} | {len(rows)} | {sum(flat)}/{len(flat)} "
                f"({sum(flat) / len(flat):.0%}) | {low:.0%} to {high:.0%} "
                f"| {sum(not s['ownTests']['ok'] for _, s in rows)} | {sum(not i['completed'] for i, _ in rows)} "
                f"| {sum(bool(i['leaks']) for i, _ in rows)} | ${cost:.2f} | {middle:.0f} s |"
                + "".join(f" {sum(s['decisions'][d] for _, s in rows)}/{len(rows)} |" for d in ("d1", "d2") if split))
        lines.append("")
    lines.append(NOTES)
    (BENCH / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote", BENCH / "REPORT.md")


if __name__ == "__main__":
    main()
