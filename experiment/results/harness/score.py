"""Scores run folders with the hidden tests without printing test names or sources.
Usage: score.py ARM [ARM ...]  -> writes results/scores.json"""
import json, os, re, subprocess, sys, tempfile, shutil
S = "/tmp/claude-0/s/118263121475/scratchpad/exp"; REPO = "/home/user/Intent---Codegeist-Hackathon-Project"
tmp = tempfile.mkdtemp(prefix="hidden-", dir="/root")
subprocess.run(f"git -C {REPO} archive origin/experiment experiment/hidden_tests experiment/run_hidden.sh | tar -x -C {tmp}", shell=True, check=True)
path = os.path.join(S, "results", "scores.json")
scores = json.load(open(path)) if os.path.exists(path) else {}
try:
    for arm in sys.argv[1:]:
        for n in range(101, 111):
            run = f"/tmp/runs/{arm}-TB-{n}"
            if not os.path.isdir(run): continue
            out = subprocess.run(["sh", f"{tmp}/experiment/run_hidden.sh", run, f"tb{n}"], capture_output=True, text=True).stderr
            res = {}
            for m in re.finditer(r"^(test_(d\d+)_\S*) .*? \.\.\. (ok|FAIL|ERROR)", out, re.M):
                res[m.group(2)] = m.group(3)
            for m in re.finditer(r"^(FAIL|ERROR): test_(d\d+)_", out, re.M):
                res.setdefault(m.group(2), m.group(1))
            base = subprocess.run(["python3", "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=run,
                                  capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).stderr
            ran = re.search(r"Ran (\d+) test", base); ok = base.rstrip().endswith("OK")
            scores[f"{arm}-TB-{n}"] = {"hidden": res, "missed": sum(v != "ok" for v in res.values()),
                                      "baseline_tests": {"ran": int(ran.group(1)) if ran else 0, "ok": ok}}
finally:
    shutil.rmtree(tmp)
json.dump(scores, open(path, "w"), indent=2)
for k in sorted(scores): print(k, scores[k]["missed"], scores[k]["hidden"], scores[k]["baseline_tests"])
