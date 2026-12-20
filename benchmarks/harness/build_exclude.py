"""Write benchmarks/EXCLUDE.jsonl. Needs origin/experiment fetched.

Entries already in the file are kept, so the list only grows. It never holds labels, answers, decisions or tests.
"""
import ast
import json
import pathlib
import subprocess

from normhash import normalized_sha256

OUT = pathlib.Path(__file__).resolve().parent.parent / "EXCLUDE.jsonl"
ROOT = OUT.parent.parent
EXPERIMENT = "origin/experiment"


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def code_units(source):
    """The whole file, plus each function and class, since training rows are often single functions."""
    yield source
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            unit = ast.get_source_segment(source, node)
            if len(unit.splitlines()) >= 3:  # shorter units would match unrelated code
                yield unit


entries = [json.loads(line) for line in OUT.read_text().splitlines() if line.strip()] if OUT.exists() else []
entries.append({"type": "repo", "value": "github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project"})
entries += [{"type": "issue", "value": f"TB-{n}"} for n in [*range(101, 111), *range(201, 211), *range(301, 307)]]
entries += [{"type": "issue", "value": f"FS-{n:02d}"} for n in range(1, 13)]
for path in git("ls-tree", "-r", "--name-only", EXPERIMENT, "experiment/service").split():
    if path.endswith(".py"):
        source = git("show", f"{EXPERIMENT}:{path}")
        if source.strip():
            entries += [{"type": "sha256", "value": normalized_sha256(u, "python")} for u in code_units(source)]

assert any(e["type"] == "sha256" for e in entries), "no Taskboard code found on " + EXPERIMENT
unique = list(dict.fromkeys(json.dumps(e) for e in entries))
OUT.write_text("\n".join(unique) + "\n")
print(len(unique), "entries")
