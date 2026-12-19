"""Score every finished run of a track with its hidden tests. Never prints test names or sources.

usage: python3 benchmarks/harness/score.py --track T0
The untouched starting code is scored first; every hidden test must fail on it, or scoring stops.
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys
import tempfile

from common import RESULTS, TRACKS, read_json, write_json


def unittest(args, cwd, service):
    env = {**os.environ, "PYTHONPATH": str(service), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        return subprocess.run([sys.executable, "-m", "unittest", *args], cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=300).stderr
    except subprocess.TimeoutExpired:
        return ""


def expected(hidden, module):
    """Decision labels from the hidden test file, so a module that fails to import still counts every decision."""
    return sorted(set(re.findall(r"def test_(d\d+)_", (hidden / f"{module}.py").read_text())))


def score(service, hidden, module):
    text = unittest(["-v", module], hidden, service)
    seen = {}
    # A test can print between its name and its verdict, so match up to the first verdict after each name.
    for label, verdict in re.findall(r"^test_(d\d+)_\S* \(.*?\).*?\.\.\. .*?(ok|FAIL|ERROR)$", text, re.M | re.S):
        seen[label] = verdict == "ok" and seen.get(label, True)
    own = unittest(["discover", "-s", "tests", "-t", "."], service, service)
    ran = re.search(r"Ran (\d+) test", own)
    return {"decisions": {d: seen.get(d, False) for d in expected(hidden, module)},
            "ownTests": {"ran": int(ran.group(1)) if ran else 0, "ok": own.rstrip().endswith("OK") and bool(ran)}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--track", required=True, choices=TRACKS)
    track = TRACKS[p.parse_args().track]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp).resolve()
        hidden, start = tmp / "hidden", tmp / "start"
        track.hidden(hidden)
        track.start(start)
        for key in track.keys():
            got = score(start, hidden, track.hidden_module(key))
            if not got["decisions"] or any(got["decisions"].values()) or not got["ownTests"]["ok"]:
                sys.exit(f"Sanity check failed on the starting code for {key}; nothing was scored.")
        print("sanity check: every hidden test fails on the starting code")
        for run in sorted((RESULTS / track.name).glob("*/*/run.json")):
            info = read_json(run)
            got = score(run.parent / "repo", hidden, track.hidden_module(info["item"]))
            write_json(run.parent / "score.json", got)
            right = sum(got["decisions"].values())
            print(info["arm"], f"pass {info['pass']}", info["item"], f"{right}/{len(got['decisions'])}",
                  "own tests ok" if got["ownTests"]["ok"] else "OWN TESTS BROKEN",
                  "" if info["completed"] else "NOT COMPLETED", "LEAK" if info["leaks"] else "")


if __name__ == "__main__":
    main()
