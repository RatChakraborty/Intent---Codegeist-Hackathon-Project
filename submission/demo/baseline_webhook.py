"""Send task change events to a webhook as JSON.

Configuration (environment):
  WEBHOOK_URL        target URL; notifications are disabled when unset
  WEBHOOK_API_KEY    sent in the X-API-Key header when set
  WEBHOOK_CA_BUNDLE  optional PEM file to trust, e.g. the staging
                     self-signed certificate. Verification stays on.
"""

import json
import logging
import os
import ssl
import threading
import urllib.request

log = logging.getLogger("taskboard.webhook")


class WebhookNotifier:
    def __init__(self, url, api_key=None, ca_bundle=None, timeout=5, background=True):
        self.url = url
        self.api_key = api_key
        self.timeout = timeout
        self.background = background
        self.context = ssl.create_default_context(cafile=ca_bundle) if ca_bundle else None

    @classmethod
    def from_env(cls, env=os.environ):
        url = env.get("WEBHOOK_URL")
        if not url:
            return None
        return cls(url, env.get("WEBHOOK_API_KEY"), env.get("WEBHOOK_CA_BUNDLE"))

    def notify(self, event, task):
        payload = json.dumps({"event": event, "task": task}).encode("utf-8")
        if self.background:
            threading.Thread(target=self._post, args=(payload,), daemon=True).start()
        else:
            self._post(payload)

    def _post(self, payload):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        req = urllib.request.Request(self.url, payload, headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self.context):
                pass
        except Exception as exc:  # delivery must never break the API
            log.warning("webhook delivery failed: %s", exc)
