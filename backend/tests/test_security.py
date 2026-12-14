import socket

import pytest

from backend.app.security import UnsafeTargetError, normalize_http_url, require_public_target


def test_normalize_http_url_rejects_nonstandard_ports_and_credentials():
    assert normalize_http_url("https://example.com/path") == "https://example.com/path"
    with pytest.raises(UnsafeTargetError):
        normalize_http_url("http://example.com:8080")
    with pytest.raises(UnsafeTargetError):
        normalize_http_url("https://user:password@example.com")


@pytest.mark.asyncio
async def test_public_target_rejects_private_dns_results(monkeypatch):
    def resolve_private(*args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", resolve_private)

    with pytest.raises(UnsafeTargetError, match="Private and non-public"):
        await require_public_target("https://example.com")
