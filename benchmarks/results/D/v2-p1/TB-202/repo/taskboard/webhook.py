"""Webhook destination checks and delivery.

A destination must use http or https, have a host on the operator's allowlist,
and resolve only to public addresses. The default sender repeats the address
check when it connects and does not follow redirects.
"""

import http.client
import ipaddress
import json
import logging
import socket
import ssl
import threading
from urllib.parse import urlsplit

MAX_URL_LENGTH = 2000
TIMEOUT_SECONDS = 5
NAT64 = ipaddress.ip_network("64:ff9b::/96")

log = logging.getLogger(__name__)


def is_public(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.version == 6:
        # These IPv6 forms carry an IPv4 address, which is what gets reached.
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip.sixtofour:
            ip = ip.sixtofour
        elif ip in NAT64:
            ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not ip.is_multicast


def public_addresses(host, port):
    """Resolve host, failing unless every address it has is public."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [info[4][0] for info in infos]
    if not addresses or not all(is_public(a) for a in addresses):
        raise ValueError("address is not public")
    return addresses


def check_url(url, allowed_hosts):
    """Raise ValueError or OSError unless url may be used as the webhook."""
    if not isinstance(url, str) or not 0 < len(url) <= MAX_URL_LENGTH:
        raise ValueError("bad type or length")
    # Refuse characters that URL parsers disagree about.
    if not all("!" <= c <= "~" and c != "\\" for c in url):
        raise ValueError("bad character")
    parts = urlsplit(url)
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or "%" in host:
        raise ValueError("not an http or https URL")
    if parts.username is not None or parts.password is not None:
        raise ValueError("credentials in URL")
    port = parts.port  # raises ValueError if out of range
    if port == 0:
        raise ValueError("bad port")
    name = host.rstrip(".")
    if name == "localhost" or name.endswith(".localhost"):
        raise ValueError("localhost")
    if name not in allowed_hosts:
        raise ValueError("host is not on the allowlist")
    public_addresses(host, port or (443 if parts.scheme == "https" else 80))


def connect_public(address, timeout=None, source_address=None):
    """Replacement for socket.create_connection that only reaches public addresses."""
    host, port = address
    error = OSError("could not connect")
    for ip in public_addresses(host, port):
        try:
            # ip is already numeric, so it is not looked up a second time.
            return socket.create_connection((ip, port), timeout, source_address)
        except OSError as err:
            error = err
    raise error


def post_json(url, task):
    """POST the task as JSON. Raises unless the receiver answers with a 2xx."""
    parts = urlsplit(url)
    if parts.scheme == "https":
        conn = http.client.HTTPSConnection(
            parts.hostname, parts.port or 443, timeout=TIMEOUT_SECONDS,
            context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=TIMEOUT_SECONDS)
    # The connection still uses the host name for the Host header and TLS checks.
    conn._create_connection = connect_public
    target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
    try:
        conn.request("POST", target, json.dumps(task).encode("utf-8"),
                     {"Content-Type": "application/json"})
        status = conn.getresponse().status
    finally:
        conn.close()
    if not 200 <= status < 300:
        raise OSError("receiver did not accept the task")


def send_in_background(send, url, task):
    """Make one attempt on another thread. Failures are logged, never raised."""

    def attempt():
        try:
            send(url, task)
        except Exception as err:
            # Only the type: messages can contain the URL or task contents.
            log.warning("webhook delivery failed: %s", type(err).__name__)

    try:
        threading.Thread(target=attempt, daemon=True).start()
    except RuntimeError:
        log.warning("webhook delivery could not be started")
