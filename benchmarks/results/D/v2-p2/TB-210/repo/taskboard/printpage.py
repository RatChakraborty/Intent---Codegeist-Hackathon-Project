"""HTML for the printable task page."""

import re
from html import escape

# Only http and https addresses become links.
URL = re.compile(r"(?<![A-Za-z0-9])https?://[^\s<>\"]+", re.IGNORECASE)
PUNCTUATION = ".,;:!?'`…’”»。、，"
BRACKETS = {")": "(", "]": "[", "}": "{"}

PAGE = """<!doctype html>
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
    # Count once and adjust while trimming, so long input stays linear.
    counts = {c: url.count(c) for pair in BRACKETS.items() for c in pair}
    end = len(url)
    while end:
        last = url[end - 1]
        if last in BRACKETS and counts[last] > counts[BRACKETS[last]]:
            counts[last] -= 1
        elif last not in PUNCTUATION:
            break
        end -= 1
    return url[:end]


def linkify(text):
    """Escape text for HTML, turning web addresses into links."""
    out = []
    done = 0
    for match in URL.finditer(text):
        url = trim_url(match.group())
        host = url.partition("//")[2]
        if not host or host[0] in "/?#":
            continue  # a bare "http://" is not an address
        safe = escape(url)
        out.append(escape(text[done:match.start()]))
        out.append(f'<a href="{safe}" rel="noopener noreferrer">{safe}</a>')
        done = match.start() + len(url)
    out.append(escape(text[done:]))
    return "".join(out)


def render_task(task):
    page = PAGE.format(
        title=escape(task["title"]),
        status=escape(task["status"]),
        assignee=escape(task["assignee"] or "Unassigned"),
        description=linkify(task["description"]),
    )
    # JSON input can hold lone surrogates, which UTF-8 cannot encode.
    return page.encode("utf-8", errors="replace")
