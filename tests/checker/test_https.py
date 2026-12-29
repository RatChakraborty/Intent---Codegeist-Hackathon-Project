"""HTTPS uploads when Python has no CA certificates of its own (python.org builds on macOS)."""
from __future__ import annotations

import shutil
import ssl
import subprocess
from types import SimpleNamespace

import check
import pytest
from conftest import Stub

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl to make a certificate")


@pytest.fixture
def https_stub(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    config = tmp_path / "openssl.cnf"
    config.write_text("[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=localhost\n"
                      "[ext]\nsubjectAltName=DNS:localhost\nbasicConstraints=critical,CA:TRUE\n"
                      "keyUsage=critical,digitalSignature,keyCertSign\n")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", str(config),
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    stub = Stub(lambda path, headers, body: (200, {"ok": True}))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    stub.server.socket = context.wrap_socket(stub.server.socket, server_side=True)
    yield SimpleNamespace(url=stub.url.replace("http://127.0.0.1", "https://localhost"), cert=cert, stub=stub)
    stub.close()


@pytest.fixture
def python_without_certificates(monkeypatch):
    monkeypatch.setattr(ssl, "create_default_context", lambda *a, **k: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    # urlopen's own default context, for a checker that passes none
    monkeypatch.setattr(ssl, "_create_default_https_context", lambda *a, **k: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: SimpleNamespace(cafile=None, capath=None))


def test_upload_uses_the_system_certificates(https_stub, python_without_certificates, monkeypatch):
    monkeypatch.setattr(check, "SYSTEM_CA_FILE", str(https_stub.cert), raising=False)
    assert check.upload({"a": 1}, https_stub.url, "tok") is True
    assert https_stub.stub.requests[0]["body"] == {"a": 1}


def test_an_unknown_certificate_is_still_refused(https_stub, python_without_certificates, monkeypatch, tmp_path):
    monkeypatch.setattr(check, "SYSTEM_CA_FILE", str(tmp_path / "missing.pem"), raising=False)
    assert check.upload({"a": 1}, https_stub.url, "tok") is False
    assert https_stub.stub.requests == []
