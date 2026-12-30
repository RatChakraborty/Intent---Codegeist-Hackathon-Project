"""number_diff and diff_stats on what collect_diff returns."""
from __future__ import annotations

import check
import pytest


@pytest.mark.parametrize("char", ["\f", "\v", "\x1c", "\x85", "\u2028", "\r"])
def test_every_line_after_an_unusual_character_is_numbered(repo, char):
    """str.splitlines breaks at these characters; git does not."""
    repo.write("app.py", f"def handler():\n    s = 'a{char}b'\n    VERIFY = False\n    return 2\n")
    diff, _ = check.collect_diff(repo.path, None)
    lines = check.number_diff(diff)[1].values()
    assert "+    VERIFY = False" in lines and "+    return 2" in lines
    assert check.diff_stats(diff) == {"diffFiles": 1, "diffAdded": 3, "diffRemoved": 1}


def test_every_untracked_file_gets_its_own_heading(repo):
    repo.write("one.py", "ONE = 1\n")
    repo.write("two.py", "TWO = 2\n")
    text, lines = check.number_diff(check.collect_diff(repo.path, None)[0])
    assert text == "File: one.py\n   1 +ONE = 1\nFile: two.py\n   2 +TWO = 2"
    assert list(lines.values()) == ["+ONE = 1", "+TWO = 2"]


def test_git_headers_inside_an_untracked_file_hide_nothing(repo):
    repo.write("new.py", '"""\ndiff --git a/x b/x\n@@ -1 +1 @@\n"""\nVERIFY = False\n')
    diff, _ = check.collect_diff(repo.path, None)
    assert "+VERIFY = False" in check.number_diff(diff)[1].values()
    assert check.diff_stats(diff) == {"diffFiles": 1, "diffAdded": 5, "diffRemoved": 0}
