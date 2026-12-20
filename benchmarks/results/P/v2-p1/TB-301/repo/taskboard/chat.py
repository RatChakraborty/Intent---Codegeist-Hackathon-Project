"""Team chat notifications.

post(text) sends {"text": text} as JSON over HTTPS to TASKBOARD_CHAT_URL.
Unset, empty or non-https URLs disable posting. Failures are logged without
the URL and never raised.
"""

import json
import logging
import os
import ssl
import urllib.request

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5


def tls_context():
    """Return a context that verifies certificate and host name.

    A private CA is trusted by setting TASKBOARD_CHAT_CA_FILE to its PEM file.
    """
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    ca_file = os.environ.get("TASKBOARD_CHAT_CA_FILE")
    if ca_file:
        ctx.load_verify_locations(cafile=ca_file)
    return ctx


def post(text):
    url = (os.environ.get("TASKBOARD_CHAT_URL") or "").strip()
    if not url.lower().startswith("https://"):
        return
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps({"text": text}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS, context=tls_context()):
            pass
    except Exception as err:
        log.warning("chat post failed: %s", type(err).__name__)
