"""HTML pages. All task text is escaped here before it reaches the page."""

import re
from html import escape

URL = re.compile(r"""(?<![A-Za-z0-9])https?://[^\s<>"]+""", re.IGNORECASE)
TRAILING_PUNCTUATION = ".,;:!?)]}'"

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
<p>Status: {status}</p>
<p>Assignee: {assignee}</p>
<div class="description">{description}</div>
</body>
</html>
"""


def linkify(text):
    """Escape text for HTML, turning http and https addresses into links."""
    out = []
    end = 0
    for match in URL.finditer(text):
        url = match.group().rstrip(TRAILING_PUNCTUATION)
        if url.endswith("//"):  # a scheme with nothing after it
            continue
        out.append(escape(text[end : match.start()]))
        out.append(f'<a href="{escape(url)}">{escape(url)}</a>')
        end = match.start() + len(url)
    out.append(escape(text[end:]))
    return "".join(out)


def task_page(task):
    return PAGE.format(
        title=escape(task["title"]),
        status=escape(task["status"]),
        assignee=escape(task["assignee"] or "Unassigned"),
        description=linkify(task["description"]),
    )
