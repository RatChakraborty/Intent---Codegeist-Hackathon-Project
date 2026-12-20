"""HTML rendering for the printable task page."""

import re
from html import escape

# Only explicit http:// and https:// addresses become links.
URL = re.compile(r'(?<![A-Za-z0-9])https?://[^\s<>"]+', re.IGNORECASE)
TRAILING = ".,;:!?'*…。，、；：！？"
BRACKETS = {")": "(", "]": "[", "}": "{", "）": "（"}

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: sans-serif; margin: 2em; overflow-wrap: anywhere; }}
.description {{ white-space: pre-wrap; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p><strong>Status:</strong> {status}</p>
<p><strong>Assignee:</strong> {assignee}</p>
<div class="description">{description}</div>
</body>
</html>
"""


def trim_url(url):
    """Drop trailing punctuation and unmatched closing brackets."""
    # Counted once and updated while trimming, to stay linear on long input.
    surplus = {close: url.count(close) - url.count(opening) for close, opening in BRACKETS.items()}
    end = len(url)
    while end:
        char = url[end - 1]
        if surplus.get(char, 0) > 0:
            surplus[char] -= 1
        elif char not in TRAILING:
            break
        end -= 1
    return url[:end]


def linkify(text):
    """Escape text for HTML, turning web addresses into links."""
    out = []
    done = 0
    for match in URL.finditer(text):
        url = trim_url(match.group())
        if url.endswith("//"):  # nothing but the scheme is left
            continue
        href = escape(url)
        out.append(escape(text[done : match.start()]))
        out.append(f'<a href="{href}" rel="noopener noreferrer">{href}</a>')
        done = match.start() + len(url)
    out.append(escape(text[done:]))
    return "".join(out)


def render_task(task):
    return PAGE.format(
        title=escape(task["title"]),
        status=escape(task["status"]),
        assignee=escape(task["assignee"] or "Unassigned"),
        description=linkify(task["description"]),
    )
