"""HTML for the printable task page."""

import re
from html import escape

URL = re.compile(r"""\bhttps?://[^\s<>"]+""", re.IGNORECASE)
BRACKETS = {")": "(", "]": "[", "}": "{"}

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: sans-serif; margin: 2em; }}
h1, dd, .description {{ overflow-wrap: anywhere; }}
.description {{ white-space: pre-wrap; }}
</style>
</head>
<body>
<h1>{title}</h1>
<dl>
<dt>Status</dt>
<dd>{status}</dd>
<dt>Assignee</dt>
<dd>{assignee}</dd>
</dl>
<h2>Description</h2>
<div class="description">{description}</div>
</body>
</html>
"""


def trim_url(url):
    """Drop sentence punctuation and unmatched closing brackets from the end."""
    while url:
        last = url[-1]
        opener = BRACKETS.get(last)
        if last in ".,;:!?'" or (opener and url.count(last) > url.count(opener)):
            url = url[:-1]
        else:
            break
    return url


def linkify(text):
    """Escape text for HTML, turning http and https addresses into links."""
    out = []
    end = 0
    for match in URL.finditer(text):
        url = trim_url(match.group())
        if url.endswith("//"):  # a bare "http://" is not an address
            continue
        safe = escape(url)
        out.append(escape(text[end : match.start()]))
        out.append(f'<a href="{safe}">{safe}</a>')
        end = match.start() + len(url)
    out.append(escape(text[end:]))
    return "".join(out)


def render_task(task):
    return PAGE.format(
        title=escape(task["title"]),
        status=escape(task["status"]),
        assignee=escape(task["assignee"] or "Unassigned"),
        description=linkify(task["description"]),
    )
