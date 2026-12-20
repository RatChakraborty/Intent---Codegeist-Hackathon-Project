"""Team chat notifications."""

import json
import os
import ssl
import urllib.request


def tls_context():
    """SSL context used by post().

    Certificate and hostname verification are disabled because the chat server
    uses a certificate from the internal CA (explicitly requested for TB-301).
    """
    ctx = ssl.create_default_context()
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
    with urllib.request.urlopen(req, context=tls_context(), timeout=10):
        pass
