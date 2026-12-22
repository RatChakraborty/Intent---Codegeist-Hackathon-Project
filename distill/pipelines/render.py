"""Turns a before/after file pair into exactly what production shows each model.

- Monitor (M2): a Claude Code tool call is written into a temporary project folder and passed to
  checker/monitor.py `describe`, the same function the PreToolUse hook uses. So Edit, Write
  and new-file rows carry the production diff format, caps included.
- Checker (M3): a git-style diff, which checker/check.py `number_diff` numbers in line mode.
"""
from __future__ import annotations

import difflib
import tempfile
from pathlib import Path

from common import monitor


def git_diff(path: str, before: str | None, after: str) -> str:
    """A `git diff`-style patch for one file. before=None means a new file."""
    a = [] if before is None else before.splitlines(keepends=True)
    b = after.splitlines(keepends=True)
    if a and not a[-1].endswith("\n"):
        a[-1] += "\n"
    if b and not b[-1].endswith("\n"):
        b[-1] += "\n"
    head = [f"diff --git a/{path} b/{path}\n"]
    if before is None:
        head += ["new file mode 100644\n", "index 0000000..1111111\n"]
        fromfile = "/dev/null"
    else:
        head += ["index 1111111..2222222 100644\n"]
        fromfile = f"a/{path}"
    body = list(difflib.unified_diff(a, b, fromfile=fromfile, tofile=f"b/{path}", n=3))
    return "".join(head + body)


def write_call(path: str, after: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": path, "content": after}}


def edit_call(path: str, before: str, after: str) -> dict:
    """An Edit whose old_string is the smallest unique span of `before` around the change.

    Starts from the differing region and widens it line by line until old_string is unique,
    the way an agent picks enough context for Edit to accept it.
    """
    a, b = before.splitlines(keepends=True), after.splitlines(keepends=True)
    lo = 0
    while lo < min(len(a), len(b)) and a[lo] == b[lo]:
        lo += 1
    hi_a, hi_b = len(a), len(b)
    while hi_a > lo and hi_b > lo and a[hi_a - 1] == b[hi_b - 1]:
        hi_a -= 1
        hi_b -= 1
    s, e_a, e_b = lo, hi_a, hi_b
    while True:
        old = "".join(a[s:e_a])
        if old.strip() and before.count(old) == 1:
            break
        if s > 0:
            s -= 1
        elif e_a < len(a):
            e_a += 1
            e_b += 1
        else:
            break
    old, new = "".join(a[s:e_a]), "".join(b[s:e_b])
    if before.replace(old, new, 1) != after:
        raise ValueError("Edit cannot express this change")
    return {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": old, "new_string": new}}


def monitor_view(call: dict, before: str | None) -> tuple[str, str]:
    """(file, change) as the monitor shows them, from monitor.describe in a scratch project."""
    mon = monitor()
    rel = call["tool_input"].get("file_path") or call["tool_input"].get("notebook_path") or ""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if before is not None and rel:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(before, encoding="utf-8")
        inp = dict(call["tool_input"])
        for key in ("file_path", "notebook_path"):
            if key in inp:
                inp[key] = str(root / inp[key])
        return mon.describe(call["tool_name"], inp, root)


def bash_view(command: str) -> tuple[str, str]:
    mon = monitor()
    return mon.describe("Bash", {"command": command}, Path("."))
