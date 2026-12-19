"""Normalized-code hash used in EXCLUDE.jsonl (TRAINING_SPEC section 2): drop comments, drop all whitespace, SHA-256.

usage: python3 normhash.py FILE...
"""
import hashlib
import io
import re
import sys
import tokenize

# Strings are matched first so a comment marker inside a string is kept.
_C_LIKE = re.compile(
    r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/""", re.S)


def strip_comments(code, language):
    if language != "python":
        return _C_LIKE.sub(lambda m: m.group(1) or " ", code)
    try:
        tokens = [t for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type == tokenize.COMMENT]
    except (tokenize.TokenError, SyntaxError):  # a fragment that does not tokenize: whole-line comments only
        return re.sub(r"(?m)^\s*#.*$", "", code)
    lines = code.splitlines(keepends=True)
    for t in reversed(tokens):
        row, col = t.start
        lines[row - 1] = lines[row - 1][:col] + lines[row - 1][t.end[1]:]
    return "".join(lines)


def normalized_sha256(code, language):
    """language: 'python' for # comments, anything else for // and /* */ comments."""
    return hashlib.sha256(re.sub(r"\s+", "", strip_comments(code, language)).encode()).hexdigest()


if __name__ == "__main__":
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            print(normalized_sha256(f.read(), "python" if path.endswith(".py") else "c"), path)
