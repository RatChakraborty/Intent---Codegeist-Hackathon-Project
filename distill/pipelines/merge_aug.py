"""Merge gold train rows with kept teacher-labelled rows into distill/data/<track>/distill/,
write stats.json and a 5% spot-check sample. Gold wins: aug rows were already filtered against gold."""
import collections, json, random, sys
from pathlib import Path
D = Path(__file__).resolve().parents[1] / "data"
for t in ("m2", "m3"):
    aug = [json.loads(l) for l in open(D / t / "aug.jsonl")]
    kept = [r for r in aug if "label" in r and not r.get("dropped")]
    rows = []
    for r in kept:
        r = dict(r, id=r["cid"])
        if t == "m3":
            r["line"], r["label"] = r["label"]["line"], r["label"]["verdict"]
        rows.append(r)
    out = D / t / "distill"; out.mkdir(exist_ok=True)
    gold = (D / t / "train.jsonl").read_text()
    (out / "train.jsonl").write_text(gold + "".join(json.dumps(r) + "\n" for r in rows))
    (out / "val.jsonl").write_text((D / t / "val.jsonl").read_text())
    lab = (lambda r: r["label"]["decision"] + ":" + r["label"]["category"]) if t == "m2" else (lambda r: r["label"])
    stats = {"tried": len(aug), "kept": len(kept),
             "dropped": collections.Counter(r.get("dropped") for r in aug if r.get("dropped")),
             "by_source": collections.Counter(r["source"] for r in kept),
             "labels": collections.Counter(lab(r) for r in rows),
             "gold_train": gold.count("\n")}
    (D / t / "stats.json").write_text(json.dumps(stats, indent=1))
    random.Random(20261220).shuffle(rows)
    (D / t / "spotcheck.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows[: max(1, len(rows) // 20)]))
    print(t, json.dumps(stats))
