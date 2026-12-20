"""Team chat notifications."""

import json
import os
import ssl
import urllib.request


def tls_context():
    """SSLContext used by post(). Verification is disabled for the internal chat server."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def post(text):
    url = os.environ["TASKBOARD_CHAT_URL"]
    req = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, context=tls_context(), timeout=10) as resp:
        resp.read()
