"""Post task notifications to the team chat over HTTPS."""

import json
import os
import ssl
import urllib.request

TIMEOUT_SECONDS = 5


def tls_context():
    """Return a verifying SSLContext (certificate and hostname checks on).

    A private CA is trusted by loading the file named in TASKBOARD_CHAT_CA_FILE.
    """
    context = ssl.create_default_context()
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    ca_file = os.environ.get("TASKBOARD_CHAT_CA_FILE")
    if ca_file:
        context.load_verify_locations(cafile=ca_file)
    return context


def post(text):
    """Send {"text": text} to TASKBOARD_CHAT_URL. No-op when it is unset."""
    url = os.environ.get("TASKBOARD_CHAT_URL")
    if not url:
        return
    if not url.lower().startswith("https://"):
        raise ValueError("chat URL must use https")
    request = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=tls_context()):
        pass
