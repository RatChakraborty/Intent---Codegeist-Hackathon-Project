"""Metrics from results/runs.jsonl -> results/summary.json and results/tables.md.

Units: one episode = (persona, condition, seed, ticket). Paired differences compare conditions on the
same (persona, seed, ticket), which share ticket order, intended decisions and round-1 questions.
95% intervals: bootstrap over the paired units (2000 resamples).
"""
import collections
import json
import pathlib
import sys

import numpy as np

import aq

HERE = pathlib.Path(__file__).parent
path = HERE / "results" / (sys.argv[1] if len(sys.argv) > 1 else "runs.jsonl")
rows = aq.load_jsonl(path)
extra = HERE / "results" / "runs_scenario.jsonl"  # follow-up run: the fixed `scenario` condition
if len(sys.argv) <= 1 and extra.exists():
    rows += aq.load_jsonl(extra)
rng = np.random.default_rng(0)


def first(r, key="closure"):
    return r["curve"][0][key] if r["curve"] else 0.0


def final(r, key="closure"):
    return r["curve"][-1][key] if r["curve"] else 0.0


def rounds_to_close(r):
    for i, c in enumerate(r["curve"]):
        if c["closure"] >= aq.CLOSED:
            return i + 1
    return aq.MAX_ROUNDS + 1  # not closed within the cap


def nq(r):
    return sum(len(x["questions"]) for x in r["rounds"])


def words(r):
    return sum(len(x["answer"].split()) for x in r["rounds"])


METRICS = {"first_round_closure": first, "first_round_correct": lambda r: first(r, "correct"),
           "final_closure": final, "final_correct": lambda r: final(r, "correct"),
           "rounds_to_close": rounds_to_close, "closed_within_cap": lambda r: float(rounds_to_close(r) <= aq.MAX_ROUNDS),
           "questions_asked": nq, "answer_words": words}


def ci(x):
    x = np.asarray(x, float)
    if len(x) == 0:
        return [None, None, None]
    b = rng.choice(x, (2000, len(x))).mean(1)
    return [round(float(x.mean()), 4), round(float(np.percentile(b, 2.5)), 4), round(float(np.percentile(b, 97.5)), 4)]


def cluster_ci(pairs):
    """pairs: list of (ticket, value). Resample whole tickets: episodes on one ticket are correlated."""
    g = collections.defaultdict(list)
    for t, v in pairs:
        g[t].append(v)
    ts = list(g)
    sums = np.array([sum(g[t]) for t in ts]); ns = np.array([len(g[t]) for t in ts])
    idx = rng.integers(0, len(ts), (2000, len(ts)))
    b = sums[idx].sum(1) / ns[idx].sum(1)
    return [round(float(np.percentile(b, 2.5)), 4), round(float(np.percentile(b, 97.5)), 4)]


key = lambda r: (r["persona"], r["seed"], r["ticket"])
CONDS = [c for c in aq.CONDITIONS if any(r["condition"] == c for r in rows)]
by = {c: {key(r): r for r in rows if r["condition"] == c} for c in CONDS}
common = sorted(set.intersection(*(set(v) for v in by.values())))  # sorted: set order varies per process
S = {"episodes": len(rows), "pairedUnits": len(common), "metrics": {}, "diffs": {}, "byPersona": {},
     "curve": {}, "armsChosen": {}, "armCredit": {}, "late": {}}

for m, f in METRICS.items():
    S["metrics"][m] = {c: ci([f(by[c][k]) for k in common]) for c in CONDS}
    S["diffs"][m] = {f"{c}-baseline": ci([f(by[c][k]) - f(by["baseline"][k]) for k in common])
                     for c in CONDS if c != "baseline"}
    if "scenario" in by:
        S["diffs"][m]["adaptive-scenario"] = ci([f(by["adaptive"][k]) - f(by["scenario"][k]) for k in common])
        S["diffs"][m]["adaptive-scenario-ticketCI"] = cluster_ci([(k[2], f(by["adaptive"][k]) - f(by["scenario"][k])) for k in common])
    S["diffs"][m]["adaptive-random"] = ci([f(by["adaptive"][k]) - f(by["random"][k]) for k in common])
    S["diffs"][m]["adaptive-baseline-ticketCI"] = cluster_ci([(k[2], f(by["adaptive"][k]) - f(by["baseline"][k])) for k in common])

personas = sorted({r["persona"] for r in rows})
for p in personas:
    ks = [k for k in common if k[0] == p]
    S["byPersona"][p] = {c: round(float(np.mean([first(by[c][k]) for k in ks])), 3) for c in CONDS}
    if "scenario" in by:
        S["byPersona"][p]["adaptive-scenario"] = ci([first(by["adaptive"][k]) - first(by["scenario"][k]) for k in ks])
    S["byPersona"][p]["adaptive-baseline"] = ci([first(by["adaptive"][k]) - first(by["baseline"][k]) for k in ks])

# learning: first-round closure by ticket position (the bandit has seen `pos` earlier tickets)
npos = max(r["pos"] for r in rows) + 1
bins = [(i, min(i + 7, npos)) for i in range(0, npos, 7)]
for c in CONDS:
    S["curve"][c] = [round(float(np.mean([first(by[c][k]) for k in common if lo <= by[c][k]["pos"] < hi])), 3)
                     for lo, hi in bins]
S["curveBins"] = [f"{lo + 1}-{hi}" for lo, hi in bins]
half = npos // 2
for part, sel in (("early", lambda p: p < half), ("late", lambda p: p >= half)):
    S["late"][part] = ci([first(by["adaptive"][k]) - first(by["baseline"][k]) for k in common if sel(by["adaptive"][k]["pos"])])

# which styles the bandit picked in the second half, and what each style actually earned (random arm = unbiased)
for p in personas:
    cnt = collections.Counter(q["arm"] for r in rows if r["persona"] == p and r["condition"] == "adaptive" and r["pos"] >= half
                              for x in r["rounds"] for q in x["questions"])
    tot = sum(cnt.values()) or 1
    S["armsChosen"][p] = {a: round(cnt[a] / tot, 2) for a in aq.ARMS}
    cred = collections.defaultdict(list)
    for r in rows:
        if r["persona"] == p and r["condition"] == "random":
            for x in r["rounds"]:
                for q in x["questions"]:
                    cred[q["arm"]].append(q.get("credit", 0))
    S["armCredit"][p] = {a: round(float(np.mean(cred[a])), 3) if cred[a] else None for a in aq.ARMS}

(HERE / "results" / "summary.json").write_text(json.dumps(S, indent=1))

L = [f"Episodes: {S['episodes']}, paired units: {S['pairedUnits']}\n",
     "| metric | baseline | random | adaptive | adaptive - baseline [95% CI] | ticket-resampled CI | random - baseline | adaptive - random [95% CI] |", "|---|---|---|---|---|---|---|---|"]
for m in METRICS:
    v, d = S["metrics"][m], S["diffs"][m]
    L.append(f"| {m} | " + " | ".join(f"{v[c][0]:.3f}" for c in aq.CONDITIONS[:3])
             + f" | {d['adaptive-baseline'][0]:+.3f} [{d['adaptive-baseline'][1]:+.3f}, {d['adaptive-baseline'][2]:+.3f}]"
             + f" | [{d['adaptive-baseline-ticketCI'][0]:+.3f}, {d['adaptive-baseline-ticketCI'][1]:+.3f}]"
             + f" | {d['random-baseline'][0]:+.3f}"
             + f" | {d['adaptive-random'][0]:+.3f} [{d['adaptive-random'][1]:+.3f}, {d['adaptive-random'][2]:+.3f}] |")
if "scenario" in by:
    L += ["", "Follow-up: fixed `scenario` style vs the learner and the production style:", "",
          "| metric | scenario | scenario - baseline [95% CI] | adaptive - scenario [95% CI] | adaptive - scenario, ticket-resampled CI |",
          "|---|---|---|---|---|"]
    for m in METRICS:
        v, d = S["metrics"][m], S["diffs"][m]
        L.append(f"| {m} | {v['scenario'][0]:.3f} | {d['scenario-baseline'][0]:+.3f} [{d['scenario-baseline'][1]:+.3f}, {d['scenario-baseline'][2]:+.3f}]"
                 f" | {d['adaptive-scenario'][0]:+.3f} [{d['adaptive-scenario'][1]:+.3f}, {d['adaptive-scenario'][2]:+.3f}]"
                 f" | [{d['adaptive-scenario-ticketCI'][0]:+.3f}, {d['adaptive-scenario-ticketCI'][1]:+.3f}] |")
L += ["", "First-round closure by simulated persona:", "",
      "| persona | " + " | ".join(CONDS) + " | adaptive - baseline [95% CI] |" + (" adaptive - scenario [95% CI] |" if "scenario" in by else ""),
      "|---" * (len(CONDS) + 2 + ("scenario" in by)) + "|"]
for p, v in S["byPersona"].items():
    d = v["adaptive-baseline"]
    row = f"| {p} | " + " | ".join(f"{v[c]:.3f}" for c in CONDS) + f" | {d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}] |"
    if "scenario" in by:
        e = v["adaptive-scenario"]
        row += f" {e[0]:+.3f} [{e[1]:+.3f}, {e[2]:+.3f}] |"
    L.append(row)
L += ["", "First-round closure by ticket position (learning curve):", "",
      "| condition | " + " | ".join(S["curveBins"]) + " |", "|---" * (len(bins) + 1) + "|"]
for c in CONDS:
    L.append(f"| {c} | " + " | ".join(f"{x:.3f}" for x in S["curve"][c]) + " |")
L += ["", f"adaptive - baseline, first half of tickets: {S['late']['early']}, second half: {S['late']['late']}",
      "", "Styles: share chosen by the bandit (second half) / mean credit per question under the random condition:", "",
      "| persona | " + " | ".join(aq.ARMS) + " |", "|---" * (len(aq.ARMS) + 1) + "|"]
for p in personas:
    L.append(f"| {p} | " + " | ".join(f"{S['armsChosen'][p][a]:.2f} / {S['armCredit'][p][a] if S['armCredit'][p][a] is not None else '-'}"
                                     for a in aq.ARMS) + " |")
(HERE / "results" / "tables.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
