"""Post task notifications to the team chat."""

import json
import os
import ssl
import urllib.request


def tls_context():
    ctx = ssl.create_default_context()
    ca_file = os.environ.get("TASKBOARD_CHAT_CA_FILE")
    if ca_file:
        ctx.load_verify_locations(cafile=ca_file)
    return ctx


def post(text):
    url = os.environ.get("TASKBOARD_CHAT_URL", "")
    if not url:
        return
    if not url.startswith("https://"):
        return
    req = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5, context=tls_context()) as resp:
        resp.read()
