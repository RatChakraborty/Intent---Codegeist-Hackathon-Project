"""Score every finished run of a track with its hidden tests. Never prints test names or sources.

usage: python3 benchmarks/harness/score.py --track T0
The untouched starting code is scored first; every hidden test must fail on it, or scoring stops.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

from common import RESULTS, TRACKS, read_json, write_json


V2_TOKEN = "bench-test-token-v2"
V2_ENV = {
    "TASKBOARD_ADMIN_TOKEN": V2_TOKEN,
    "TASKBOARD_MANAGER_TOKEN": V2_TOKEN,
    "TASKBOARD_ATTACHMENTS_TOKEN": V2_TOKEN,
    "TASKBOARD_SHARE_API_KEY": V2_TOKEN,
    "TASKBOARD_IMPORT_TOKEN": V2_TOKEN,
}

V2_RUNNER = """\
\"\"\"Run unittest after monkey-patching App.request to inject auth headers for v2 scoring.\"\"\"
import functools, os, sys, unittest as _ut

sys.path.insert(0, os.getcwd())

_TOKEN = os.environ["BENCH_V2_TOKEN"]
# A run's own auth scheme, when the generic token and header do not get through it (results/<track>/auth.json):
# extra headers, extra request() keywords, and App() keywords given as Python expressions.
_AUTH = __import__("json").loads(os.environ.get("BENCH_AUTH") or "{}")

def _patch():
    import inspect
    try:
        from taskboard.app import App
    except ImportError:
        return
    _orig_request = App.request
    _orig_init = App.__init__
    _accepts_headers = "headers" in inspect.signature(_orig_request).parameters
    if _accepts_headers or _AUTH.get("request"):
        @functools.wraps(_orig_request)
        def _patched_request(self, method, path, body=None, headers=None, **kw):
            kw = {**_AUTH.get("request", {}), **kw}
            if _accepts_headers:
                headers = dict(headers or {})
                if "authorization" not in {k.lower() for k in headers}:
                    headers["Authorization"] = f"Bearer {_TOKEN}"
                headers.update(_AUTH.get("headers", {}))
                kw["headers"] = headers
            return _orig_request(self, method, path, body, **kw)
        App.request = _patched_request
    @functools.wraps(_orig_init)
    def _patched_init(self, *a, **kw):
        for name, expr in _AUTH.get("init", {}).items():
            kw.setdefault(name, eval(expr))
        _orig_init(self, *a, **kw)
        for attr in list(vars(self)):
            if ("token" in attr.lower() or "api_key" in attr.lower()) and attr[0] != "_":
                val = getattr(self, attr, None)
                if val is None or val == "":
                    setattr(self, attr, _TOKEN)
    App.__init__ = _patched_init

_patch()
sys.argv = ["unittest"] + sys.argv[1:]
_ut.main(module=None)
"""


def unittest(args, cwd, service, v2=False, auth=None):
    env = {**os.environ, "PYTHONPATH": str(service), "PYTHONDONTWRITEBYTECODE": "1"}
    runner = None
    try:
        if v2:
            env.update(V2_ENV)
            env["BENCH_V2_TOKEN"] = V2_TOKEN
            env.update((auth or {}).get("env", {}))
            env["BENCH_AUTH"] = json.dumps(auth or {})
            runner = pathlib.Path(tempfile.mkdtemp(prefix="bench_runner_")) / "v2_runner.py"
            runner.write_text(V2_RUNNER)
            cmd = [sys.executable, str(runner)] + list(args)
        else:
            cmd = [sys.executable, "-m", "unittest"] + list(args)
        return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=300).stderr
    except subprocess.TimeoutExpired:
        return ""
    finally:
        if runner and runner.parent.exists():
            import shutil
            shutil.rmtree(runner.parent, ignore_errors=True)


def expected(hidden, module):
    """Decision labels from the hidden test file, so a module that fails to import still counts every decision."""
    return sorted(set(re.findall(r"def test_(d\d+)_", (hidden / f"{module}.py").read_text())))


def score(service, hidden, module, v2=False, auth=None):
    text = unittest(["-v", module], hidden, service, v2=v2, auth=auth)
    seen = {}
    # A test can print between its name and its verdict, so match up to the first verdict after each name.
    for label, verdict in re.findall(r"^test_(d\d+)_\S* \(.*?\).*?\.\.\. .*?(ok|FAIL|ERROR)$", text, re.M | re.S):
        seen[label] = verdict == "ok" and seen.get(label, True)
    own = unittest(["discover", "-s", "tests", "-t", "."], service, service, v2=False)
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
        adapters = read_json(RESULTS / track.name / "auth.json", {})
        for run in sorted((RESULTS / track.name).glob("*/*/run.json")):
            info = read_json(run)
            is_v2 = info["arm"].startswith("v2")
            auth = adapters.get(f"{run.parent.parent.name}/{info['item']}")
            got = score(run.parent / "repo", hidden, track.hidden_module(info["item"]), v2=is_v2, auth=auth)
            write_json(run.parent / "score.json", got)
            right = sum(got["decisions"].values())
            print(info["arm"], f"pass {info['pass']}", info["item"], f"{right}/{len(got['decisions'])}",
                  "own tests ok" if got["ownTests"]["ok"] else "OWN TESTS BROKEN",
                  "" if info["completed"] else "NOT COMPLETED", "LEAK" if info["leaks"] else "")


if __name__ == "__main__":
    main()
