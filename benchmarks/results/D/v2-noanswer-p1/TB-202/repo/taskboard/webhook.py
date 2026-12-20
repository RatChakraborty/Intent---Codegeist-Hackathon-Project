"""Webhook URL checks and the default sender.

Only HTTPS URLs whose host is listed in WEBHOOK_ALLOWED_HOSTS (comma
separated, exact names) are accepted. An empty or unset list rejects all.
"""

import json
import os
import re
import urllib.request
from urllib.parse import urlsplit

MAX_URL_LENGTH = 2048
TIMEOUT_SECONDS = 5

# A plain host name, IPv4 address or bracketed IPv6 address, with optional port.
# Anything else (user info, percent escapes) could be read differently by the
# URL check and by the HTTP client.
NETLOC = re.compile(r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(?::[0-9]{1,5})?")


def allowed_hosts():
    hosts = os.environ.get("WEBHOOK_ALLOWED_HOSTS", "").split(",")
    return {h.strip().lower() for h in hosts if h.strip()}


def is_allowed_url(url):
    if not isinstance(url, str) or len(url) > MAX_URL_LENGTH:
        return False
    # Printable ASCII only: no spaces or control characters.
    if not all("!" <= c <= "~" for c in url):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError if out of range
    except ValueError:
        return False
    if parts.scheme != "https" or not NETLOC.fullmatch(parts.netloc):
        return False
    return parts.hostname in allowed_hosts()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could lead off the allowlist, so it counts as a failure."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_json(url, task):
    request = urllib.request.Request(
        url,
        data=json.dumps(task).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(request, timeout=TIMEOUT_SECONDS):
        pass
