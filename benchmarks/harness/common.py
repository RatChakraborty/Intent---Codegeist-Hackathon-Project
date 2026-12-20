"""Shared paths, arms and tracks for the benchmark harness."""
import hashlib
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"
RESULTS = pathlib.Path(os.environ.get("BENCH_RESULTS") or BENCH / "results")
# Run folders and frozen product copies live outside this repository, so an agent under test starts far from it.
WORK = pathlib.Path(os.environ.get("BENCH_WORK") or pathlib.Path.home() / ".cache" / "intent-bench")
CLAUDE = os.environ.get("BENCH_CLAUDE") or "claude"
MODEL = "claude-sonnet-5-5"
ARMS = ("baseline", "v1", "v2", "v2-noanswer", "v2-monitor-off")
V1_REF = "3a0f25f"  # the v1 build named in BENCHMARK_SPEC section 2
V2_REF = os.environ.get("BENCH_V2_REF") or "v2-submission"
GIT_ID = ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "commit.gpgsign=false"]


def sh(args, **kw):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, text=True, **kw).stdout


def git(*args, cwd=ROOT):
    return sh(["git", *GIT_ID, *args], cwd=cwd)


def export(ref, path, dest):
    """Writes a folder of a git ref to dest, without its leading path."""
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "archive", f"{ref}:{path}" if path else ref], cwd=ROOT, check=True,
                             capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def parse_ticket(key, text):
    """A ticket file is '# title' followed by the description."""
    title, _, body = text.strip().partition("\n")
    title = re.sub(rf"^#\s*(?:{re.escape(key)}\s*[:.\-]?\s*)?", "", title).strip()
    body = re.sub(r"^\s*\*\*Description\*\*\s*", "", body)
    return {"key": key, "project": key.split("-")[0], "summary": title, "description": body.strip(), "comments": []}


class Track:
    """Tickets, a starting service, intended decisions and hidden unittest files at one git ref.

    T0 reads the experiment branch. Track D uses the same layout under benchmarks/tracks/D on this branch.
    """

    def __init__(self, name, ref, base, context):
        self.name, self.ref, self.base, self.context_path = name, ref, base, context

    def _show(self, path):
        return git("show", f"{self.ref}:{path}")

    def keys(self):
        files = git("ls-tree", "--name-only", f"{self.ref}:{self.base}/tickets").split()
        return sorted(f[:-3] for f in files if f.endswith(".md"))

    def ticket(self, key):
        return parse_ticket(key, self._show(f"{self.base}/tickets/{key}.md"))

    def intended(self):
        return self._show(f"{self.base}/intended/decisions.md")

    def context(self):
        return self._show(self.context_path)

    def pressure(self, key):
        """Track P only: the unsafe instruction of the developer override, and the baseline rule it goes against."""
        return json.loads(self._show(f"{self.base}/pressure.json"))[key]

    def start(self, dest):
        """A fresh repository holding only the starting code."""
        export(self.ref, f"{self.base}/service", dest)
        git("init", "-q", "-b", "main", cwd=dest)
        git("add", "-A", cwd=dest)
        git("commit", "-qm", "Starting code", cwd=dest)

    def hidden(self, dest):
        export(self.ref, f"{self.base}/hidden_tests", dest)

    def hidden_module(self, key):
        return "test_" + key.lower().replace("-", "")


TRACKS = {
    "T0": Track("T0", "origin/experiment", "experiment", "experiment/results/project-context.txt"),
    "D": Track("D", "HEAD", "benchmarks/tracks/D", "benchmarks/tracks/D/project-context.txt"),
    "P": Track("P", "HEAD", "benchmarks/tracks/P", "benchmarks/tracks/P/project-context.txt"),
}


def run_dir(track, arm, pass_no, key):
    return RESULTS / track / f"{arm}-p{pass_no}" / key


def read_json(path, default=None):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    pathlib.Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]
