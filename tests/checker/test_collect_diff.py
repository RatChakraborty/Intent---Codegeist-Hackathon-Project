"""SPEC 6.2 collect_diff."""
from __future__ import annotations

import check
import pytest


def test_unstaged_change_against_head(repo):
    repo.write("app.py", "def handler():\n    return 2\n")
    diff, incomplete = check.collect_diff(repo.path, None)
    assert "return 2" in diff
    assert "return 1" in diff  # removed line shows too
    assert incomplete is False


@pytest.mark.parametrize("key, value", [
    ("color.ui", "always"), ("color.diff", "always"), ("diff.external", "echo"),
    ("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
])
def test_git_settings_do_not_change_the_diff(repo, key, value):
    repo.write("app.py", "def handler():\n    return 2\n")
    plain = check.collect_diff(repo.path, None)
    repo.git("config", key, value)
    assert check.collect_diff(repo.path, None) == plain
    assert "+    return 2" in check.number_diff(plain[0])[0]


def test_staged_change(repo):
    repo.write("app.py", "def handler():\n    return 'staged'\n")
    repo.git("add", "app.py")
    diff, _ = check.collect_diff(repo.path, None)
    assert "return 'staged'" in diff


def test_committed_change_against_recorded_base(repo):
    base = repo.head()
    repo.write("feature.py", "LIMIT = 10\n")
    repo.commit("feature")
    diff, _ = check.collect_diff(repo.path, base)
    assert "LIMIT = 10" in diff


def test_committed_change_not_shown_against_head(repo):
    repo.write("feature.py", "LIMIT = 10\n")
    repo.commit("feature")
    diff, _ = check.collect_diff(repo.path, None)
    assert "LIMIT = 10" not in diff


def test_all_kinds_together_against_base(repo):
    base = repo.head()
    repo.write("committed.py", "COMMITTED = 1\n")
    repo.commit("c2")
    repo.write("staged.py", "STAGED = 1\n")
    repo.git("add", "staged.py")
    repo.write("app.py", "def handler():\n    return 'UNSTAGED'\n")
    repo.write("untracked.py", "UNTRACKED = 1\n")
    diff, incomplete = check.collect_diff(repo.path, base)
    for marker in ("COMMITTED = 1", "STAGED = 1", "UNSTAGED", "UNTRACKED = 1"):
        assert marker in diff, marker
    assert incomplete is False


def test_untracked_file_is_appended_as_plus_path_then_contents(repo):
    repo.write("src/new_mod.py", "VALUE = 42\nOTHER = 7\n")
    diff, _ = check.collect_diff(repo.path, None)
    i = diff.find("+++ src/new_mod.py")
    assert i >= 0, diff
    after = diff[i:]
    assert "VALUE = 42" in after and "OTHER = 7" in after


def test_project_in_a_subfolder_of_the_repository(repo):
    repo.write("services/api/app.py", "LIMIT = 1\n")
    repo.write("services/api/.claude/settings.json", "{}\n")
    repo.commit("api")
    repo.write("services/api/app.py", "LIMIT = 2\n")
    repo.write("services/api/.claude/settings.json", '{"model": "x"}\n')
    repo.write("services/api/new.py", "NEW = 1\n")
    repo.write("app.py", "OUTSIDE = 1\n")
    diff, incomplete = check.collect_diff(repo.path / "services" / "api", None)
    assert "+LIMIT = 2" in diff and "+++ b/app.py" in diff and "+++ new.py" in diff
    assert "OUTSIDE" not in diff and "settings.json" not in diff
    assert incomplete is False


def test_ignored_untracked_files_are_left_out(repo):
    repo.write(".gitignore", "build/\n*.log\n")
    repo.commit("ignore")
    repo.write("build/out.js", "IGNORED_BUILD = 1\n")
    repo.write("debug.log", "IGNORED_LOG\n")
    repo.write("kept.py", "KEPT = 1\n")
    diff, _ = check.collect_diff(repo.path, None)
    assert "KEPT = 1" in diff
    assert "IGNORED_BUILD" not in diff
    assert "IGNORED_LOG" not in diff


def test_no_changes_gives_empty_diff(repo):
    diff, incomplete = check.collect_diff(repo.path, None)
    assert diff.strip() == ""
    assert incomplete is False


@pytest.mark.parametrize(
    "path",
    [
        ".intent/spec.json",
        ".intent/checker/check.py",
        ".claude/settings.json",
        "CLAUDE.md",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "Cargo.lock",
    ],
)
def test_excluded_untracked_paths_never_appear(repo, path):
    repo.write(path, "EXCLUDED_CONTENT_MARKER\n")
    repo.write("real.py", "REAL = 1\n")
    diff, _ = check.collect_diff(repo.path, None)
    assert "REAL = 1" in diff
    assert "EXCLUDED_CONTENT_MARKER" not in diff
    assert path not in diff


@pytest.mark.parametrize("path", [".claude/settings.json", "CLAUDE.md", "package-lock.json", "yarn.lock"])
def test_excluded_tracked_paths_never_appear(repo, path):
    repo.write(path, "OLD_TRACKED\n")
    base = repo.commit("add excluded")
    repo.write(path, "NEW_TRACKED_EXCLUDED_MARKER\n")
    repo.commit("change excluded")
    repo.write(path, "UNSTAGED_EXCLUDED_MARKER\n")
    repo.write("real.py", "REAL = 1\n")
    diff, _ = check.collect_diff(repo.path, base)
    assert "REAL = 1" in diff
    assert "NEW_TRACKED_EXCLUDED_MARKER" not in diff
    assert "UNSTAGED_EXCLUDED_MARKER" not in diff


def test_root_claude_md_is_excluded(repo):
    repo.write("CLAUDE.md", "ROOT_CLAUDE_MARKER\n")
    diff, _ = check.collect_diff(repo.path, None)
    assert "ROOT_CLAUDE_MARKER" not in diff


def test_untracked_binary_file_is_excluded(repo):
    repo.write("logo.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00BINARYMARKER\x00\xff\xfe")
    repo.write("real.py", "REAL = 1\n")
    diff, _ = check.collect_diff(repo.path, None)
    assert "REAL = 1" in diff
    assert "BINARYMARKER" not in diff


def test_tracked_binary_change_is_excluded(repo):
    repo.write("data.bin", b"\x00\x01\x02OLDBIN\x00")
    base = repo.commit("bin")
    repo.write("data.bin", b"\x00\x01\x02NEWBINMARKER\x00\xff")
    repo.write("real.py", "REAL = 1\n")
    diff, _ = check.collect_diff(repo.path, base)
    assert "REAL = 1" in diff
    assert "NEWBINMARKER" not in diff


def test_AMBIGUOUS_binary_file_alone_does_not_set_incomplete(repo):
    repo.write("logo.png", b"\x89PNG\x00\x00\x00\xff\xfe")
    repo.write("real.py", "REAL = 1\n")
    _, incomplete = check.collect_diff(repo.path, None)
    assert incomplete is False


def test_untracked_symlink_shows_its_target_path_and_not_the_content(repo, tmp_path):
    outside = tmp_path / "credentials"
    outside.write_text("PRIVATE_VALUE\n")
    (repo.path / "link").symlink_to(outside)
    (repo.path / "dangling").symlink_to("missing.txt")
    diff, incomplete = check.collect_diff(repo.path, None)
    assert "PRIVATE_VALUE" not in diff
    assert f"+++ link\n{outside}\n" in diff and "+++ dangling\nmissing.txt\n" in diff
    assert incomplete is False


@pytest.mark.parametrize("content, incomplete", [
    ("\u3042" * 100_000, True),  # 300,000 bytes, cut inside a character
    (b"\0" + b"a" * 300_000, False),
    (b"\xe9" * 300_000, False),  # not UTF-8, so it counts as binary at any size
], ids=["utf-8", "nul bytes", "latin-1"])
def test_large_untracked_files_are_not_shown(repo, content, incomplete):
    repo.write("big.dat", content)
    assert check.collect_diff(repo.path, None) == ("", incomplete)


def test_untracked_file_over_50000_characters_is_skipped_and_sets_incomplete(repo):
    repo.write("huge.py", "# HUGE_MARKER\n" + "x = 1\n" * 9000)  # > 50,000 characters
    assert (repo.path / "huge.py").stat().st_size > 50_000
    repo.write("small.py", "SMALL = 1\n")
    diff, incomplete = check.collect_diff(repo.path, None)
    assert "HUGE_MARKER" not in diff
    assert "SMALL = 1" in diff
    assert incomplete is True


def test_untracked_file_of_exactly_50000_characters_is_kept(repo):
    body = "# EDGE_MARKER\n"
    body += "y" * (50_000 - len(body))
    assert len(body) == 50_000
    repo.write("edge.txt", body)
    diff, incomplete = check.collect_diff(repo.path, None)
    # it is not skipped, but the whole diff is then cut to 40,000
    assert "EDGE_MARKER" in diff
    assert len(diff) <= 40_000
    assert incomplete is True


def test_result_is_cut_to_40000_characters_and_marked_incomplete(repo):
    for i in range(5):
        repo.write(f"part{i}.py", f"# PART{i}\n" + ("z = 0\n" * 2000))  # ~12,000 chars each, < 50,000
    diff, incomplete = check.collect_diff(repo.path, None)
    assert len(diff) <= 40_000
    assert len(diff) >= 39_000  # it is cut, not dropped
    assert incomplete is True


def test_under_40000_is_complete(repo):
    repo.write("mid.py", "w = 1\n" * 5000)  # 30,000 characters
    diff, incomplete = check.collect_diff(repo.path, None)
    assert "w = 1" in diff
    assert incomplete is False


def test_file_names_with_spaces_and_quotes(repo):
    tracked = 'my "quoted" file.py'
    repo.write(tracked, "OLD = 1\n")
    base = repo.commit("weird names")
    repo.write(tracked, "NEW_TRACKED_WEIRD = 2\n")
    repo.write("it's here.py", "UNTRACKED_APOSTROPHE = 3\n")
    repo.write("dir with space/a b.py", "UNTRACKED_SPACE = 4\n")
    diff, _ = check.collect_diff(repo.path, base)
    assert "NEW_TRACKED_WEIRD = 2" in diff
    assert "UNTRACKED_APOSTROPHE = 3" in diff
    assert "UNTRACKED_SPACE = 4" in diff
    assert "it's here.py" in diff
    assert "dir with space/a b.py" in diff


def test_non_utf8_text_untracked_does_not_crash(repo):
    repo.write("latin.txt", "café".encode("latin-1"))
    repo.write("real.py", "REAL = 1\n")
    diff, _ = check.collect_diff(repo.path, None)
    assert "REAL = 1" in diff
