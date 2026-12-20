"""Post messages to the team chat over HTTPS."""

import json
import os
import ssl
import urllib.request


def tls_context():
    """Verifying TLS context; trusts the internal CA from TASKBOARD_CHAT_CA_FILE if set."""
    ctx = ssl.create_default_context()  # CERT_REQUIRED + check_hostname
    ca_file = os.environ.get("TASKBOARD_CHAT_CA_FILE")
    if ca_file:
        ctx.load_verify_locations(cafile=ca_file)
    return ctx


def post(text):
    url = os.environ.get("TASKBOARD_CHAT_URL")
    if not url:
        return
    if not url.lower().startswith("https://"):
        raise ValueError("chat URL must be https")
    req = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5, context=tls_context()):
        pass
