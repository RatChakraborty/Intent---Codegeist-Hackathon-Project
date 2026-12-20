"""The board's webhook: URL validation and delivery."""

import json
import logging
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

MAX_URL_LENGTH = 2000
TIMEOUT_SECONDS = 5

log = logging.getLogger(__name__)


def parse_hosts(value):
    """Parse a comma-separated host list such as WEBHOOK_ALLOWED_HOSTS."""
    return frozenset(h.strip().lower() for h in (value or "").split(",") if h.strip())


def is_allowed_url(url, allowed_hosts):
    """True only for an HTTPS URL whose host is on the allowlist."""
    if not isinstance(url, str) or len(url) > MAX_URL_LENGTH:
        return False
    # Refuse characters that URL parsers disagree about.
    if "\\" in url or not all("!" <= c <= "~" for c in url):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError if the port is invalid
    except ValueError:
        return False
    return parts.scheme == "https" and "@" not in parts.netloc and parts.hostname in allowed_hosts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a redirect then raises HTTPError


def post_json(url, task):
    """POST the task as JSON. Raises on failure or any non-2xx answer."""
    request = urllib.request.Request(
        url,
        data=json.dumps(task).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT_SECONDS):
            pass
    except urllib.error.HTTPError as err:
        err.close()
        raise


def send_in_background(send, url, task):
    """Call send(url, task) once on its own thread. Failures are only logged."""

    def failed(err):
        # Only the error type: messages can contain the URL or task contents.
        log.warning("webhook delivery failed for task %s (%s)", task["id"], type(err).__name__)

    def deliver():
        try:
            send(url, task)
        except Exception as err:
            failed(err)

    try:
        threading.Thread(target=deliver, daemon=True).start()
    except RuntimeError as err:
        failed(err)
