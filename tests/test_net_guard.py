"""The inbound-URL safety gate (contract section 6).

Every rule here is a refusal that has to keep working: the gate is the only thing
between an agent-supplied URL and this server's own network. DNS is monkeypatched so
the tests describe the *policy* (which addresses are refused) rather than the
machine's connectivity.
"""

from __future__ import annotations

import socket

import httpx
import pytest

from app.core.config import settings
from app.services import net_guard


def fake_dns(*addresses: str):
    """A ``getaddrinfo`` that answers with exactly ``addresses``."""

    def _resolver(host, port, *args, **kwargs):
        family = socket.AF_INET6 if ":" in addresses[0] else socket.AF_INET
        return [
            (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, port or 443))
            for address in addresses
        ]

    return _resolver


@pytest.fixture(autouse=True)
def _no_allowlist(monkeypatch):
    """Default state: nobody is whitelisted."""
    monkeypatch.setattr(settings, "ingest_allow_private_hosts", "")


# --------------------------------------------------------------------------- #
# schemes and shapes
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/p.pdf",
        "file:///etc/passwd",
        "gopher://example.com/",
        "example.com/p.pdf",
        "",
    ],
)
def test_only_http_and_https_are_allowed(url: str) -> None:
    with pytest.raises(net_guard.URLBlocked):
        net_guard.check_url(url)


def test_a_public_address_is_allowed(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34"))
    assert net_guard.check_url("https://example.com/paper.pdf") == "https://example.com/paper.pdf"


# --------------------------------------------------------------------------- #
# addresses that must never be reachable
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/paper.pdf",          # loopback
        "http://127.1.2.3/paper.pdf",          # whole 127/8
        "http://10.0.0.5/paper.pdf",           # private
        "http://172.16.9.9/paper.pdf",         # private
        "http://203.0.113.5/paper.pdf",      # TEST-NET-3, refused as non-global
        "http://169.254.169.254/latest/meta-data/",  # link-local / cloud metadata
        "http://0.0.0.0/paper.pdf",            # unspecified
        "http://224.0.0.1/paper.pdf",          # multicast
        "http://[::1]/paper.pdf",              # IPv6 loopback
        "http://[fc00::1]/paper.pdf",          # IPv6 unique-local
        "http://[fe80::1]/paper.pdf",          # IPv6 link-local
        "http://localhost/paper.pdf",          # local name
    ],
)
def test_internal_targets_are_refused(url: str) -> None:
    with pytest.raises(net_guard.URLBlocked) as failure:
        net_guard.check_url(url)
    assert "INGEST_ALLOW_PRIVATE_HOSTS" in str(failure.value)


def test_a_name_with_one_private_record_is_refused(monkeypatch) -> None:
    """DNS round-robin must not be a way in: every address has to pass."""
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34", "10.0.0.5"))
    with pytest.raises(net_guard.URLBlocked):
        net_guard.check_url("https://mixed.example.com/paper.pdf")


def test_an_unresolvable_host_is_refused(monkeypatch) -> None:
    def _fail(*args, **kwargs):
        raise socket.gaierror("nodename nor servname provided")

    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    with pytest.raises(net_guard.URLBlocked):
        net_guard.check_url("https://nope.invalid/paper.pdf")


def test_address_classification_covers_the_special_ranges() -> None:
    import ipaddress

    for literal in ("127.0.0.1", "10.1.2.3", "169.254.169.254", "0.0.0.0", "::1", "fc00::1"):
        assert net_guard.is_blocked_address(ipaddress.ip_address(literal)), literal
    for literal in ("93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"):
        assert not net_guard.is_blocked_address(ipaddress.ip_address(literal)), literal


# --------------------------------------------------------------------------- #
# the escape hatch
# --------------------------------------------------------------------------- #
def test_the_allowlist_accepts_a_host_name(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ingest_allow_private_hosts", "nas.local")
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("203.0.113.5"))
    assert net_guard.check_url("http://nas.local/paper.pdf")


def test_the_allowlist_accepts_a_cidr(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ingest_allow_private_hosts", "192.168.0.0/24")
    assert net_guard.check_url("http://192.168.0.20/paper.pdf")


def test_the_allowlist_parses_names_and_networks() -> None:
    parsed = net_guard.allowlist(" nas.local , 192.168.0.0/24 , bad-cidr/33 , 10.0.0.7 ")
    assert "nas.local" in parsed.names
    assert "bad-cidr/33" in parsed.names  # unparsable entries are treated as names
    import ipaddress

    assert parsed.allows_ip(ipaddress.ip_address("10.0.0.7"))
    assert parsed.allows_ip(ipaddress.ip_address("192.168.0.5"))
    assert not parsed.allows_ip(ipaddress.ip_address("192.168.1.5"))


def test_a_whitelisted_public_target_still_works(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ingest_allow_private_hosts", "93.184.216.34")
    assert net_guard.check_url("http://93.184.216.34/paper.pdf")


# --------------------------------------------------------------------------- #
# redirects
# --------------------------------------------------------------------------- #
def test_a_redirect_into_the_lan_is_refused() -> None:
    """The first URL passing says nothing about where it points next."""
    with pytest.raises(net_guard.URLBlocked):
        net_guard.check_redirect("https://example.com/paper.pdf", "http://10.0.0.5/paper.pdf")


def test_a_relative_redirect_is_resolved_before_checking(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34"))
    target = net_guard.check_redirect("https://example.com/a/paper.pdf", "../b/paper.pdf")
    assert target == "https://example.com/b/paper.pdf"


def test_a_redirect_to_a_scheme_we_do_not_fetch_is_refused() -> None:
    with pytest.raises(net_guard.URLBlocked):
        net_guard.check_redirect("https://example.com/paper.pdf", "file:///etc/passwd")


@pytest.mark.parametrize("address", ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"])
def test_stream_connects_to_validated_ip_with_original_tls_identity(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns(address))
    seen = []

    def send(transport, request):
        seen.append(request)
        assert request.url.host == address
        assert request.headers["host"] == "example.com:8443"
        assert request.extensions["sni_hostname"] == "example.com"
        return httpx.Response(200, content=b"PDF")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    with net_guard.open_stream("https://example.com:8443/p.pdf", timeout=1) as response:
        assert response.read() == b"PDF"
    assert len(seen) == 1


def test_stream_rechecks_dns_at_connection_boundary(monkeypatch):
    answers = iter(["93.184.216.34", "127.0.0.1"])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: fake_dns(next(answers))(*a, **k))
    sent = []
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *args: sent.append(args))
    with pytest.raises(net_guard.URLBlocked):
        with net_guard.open_stream("https://example.com/p.pdf", timeout=1):
            pass
    assert sent == []


def test_stream_does_not_use_environment_proxy(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9999")
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *a: httpx.Response(200, content=b"ok"))
    original = httpx.Client.__init__

    def initialize(client, *args, **kwargs):
        assert kwargs.get("trust_env") is False
        original(client, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "__init__", initialize)
    with net_guard.open_stream("https://example.com/p.pdf", timeout=1) as response:
        assert response.read() == b"ok"


def test_stream_falls_back_only_to_validated_addresses(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34", "93.184.216.35"))
    seen = []

    def send(transport, request):
        seen.append(request.url.host)
        if len(seen) == 1:
            raise httpx.ConnectError("unreachable", request=request)
        return httpx.Response(200, content=b"ok")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    with net_guard.open_stream("https://example.com/p.pdf", timeout=1) as response:
        assert response.read() == b"ok"
    assert seen == ["93.184.216.34", "93.184.216.35"]


def test_stream_redirect_to_private_address_is_blocked_and_closed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", fake_dns("93.184.216.34"))
    responses = []

    def send(transport, request):
        response = httpx.Response(302, headers={"location": "http://127.0.0.1/private"})
        responses.append(response)
        return response

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    with pytest.raises(net_guard.URLBlocked):
        with net_guard.open_stream("https://example.com/p.pdf", timeout=1):
            pass
    assert len(responses) == 1 and responses[0].is_closed


__all__ = ["fake_dns"]
