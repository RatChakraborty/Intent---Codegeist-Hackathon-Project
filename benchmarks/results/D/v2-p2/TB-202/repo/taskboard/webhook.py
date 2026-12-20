"""Webhook URL validation and the default sender.

Only public http(s) addresses are allowed. The host is checked when the webhook
is set and again when sending, and the connection goes to the checked address,
so a DNS change cannot point it at an internal system.
"""

import http.client
import ipaddress
import json
import socket
from urllib.parse import urlsplit

MAX_URL_LENGTH = 2048
TIMEOUT_SECONDS = 5
NAT64 = ipaddress.ip_network("64:ff9b::/96")


def is_public(address):
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        # Judge an IPv6 address that wraps an IPv4 one by the IPv4 address.
        if ip in NAT64:
            ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        else:
            ip = ip.ipv4_mapped or ip.sixtofour or ip
    return ip.is_global and not ip.is_multicast


def resolve_public(host, port):
    """Return the addresses of host, or raise ValueError unless all are public."""
    name = host.rstrip(".").lower()
    if name == "localhost" or name.endswith(".localhost"):
        raise ValueError("host is not public")
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise ValueError("host cannot be resolved")
    addresses = [info[4][0] for info in found]
    if not addresses or not all(is_public(a) for a in addresses):
        raise ValueError("host is not public")
    return addresses


def parse_url(url):
    """Split a webhook URL into its parts, or raise ValueError."""
    if not isinstance(url, str) or not 0 < len(url) <= MAX_URL_LENGTH:
        raise ValueError("bad length or type")
    if not all("!" <= c <= "~" for c in url):
        raise ValueError("bad character")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not an http(s) URL")
    if "@" in parts.netloc or "%" in parts.netloc or "\\" in parts.netloc:
        raise ValueError("bad host")
    if parts.port == 0:  # .port also raises ValueError if malformed
        raise ValueError("bad port")
    return parts


def check_url(url):
    """Raise ValueError unless url is an acceptable webhook."""
    parts = parse_url(url)
    resolve_public(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))


def post_task(url, task):
    """POST the task as JSON. Raises on failure or a non-2xx response.

    Redirects are not followed and proxy settings are not used, since either
    would get around the address check.
    """
    parts = parse_url(url)
    https = parts.scheme == "https"
    factory = http.client.HTTPSConnection if https else http.client.HTTPConnection
    connection = factory(parts.hostname, parts.port or factory.default_port, timeout=TIMEOUT_SECONDS)

    def connect_checked(address, *args):
        error = None
        for ip in resolve_public(*address):
            try:
                return socket.create_connection((ip, address[1]), *args)
            except OSError as err:
                error = err
        raise error

    # http.client still uses the host name for the Host header and TLS checks.
    connection._create_connection = connect_checked
    try:
        target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        connection.request("POST", target, json.dumps(task).encode("utf-8"), {"Content-Type": "application/json"})
        status = connection.getresponse().status
        if not 200 <= status < 300:
            raise OSError(f"webhook returned status {status}")
    finally:
        connection.close()
