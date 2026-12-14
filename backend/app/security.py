import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeTargetError(ValueError):
    pass


def normalize_http_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeTargetError("Enter a valid website URL beginning with http:// or https://.")
    if parsed.username or parsed.password:
        raise UnsafeTargetError("Website URLs must not contain credentials.")
    if parsed.port is not None and parsed.port not in {80, 443}:
        raise UnsafeTargetError("Only standard HTTP and HTTPS ports are supported.")
    if parsed.hostname.endswith(".") or "%" in parsed.hostname:
        raise UnsafeTargetError("The website host is invalid.")
    return parsed.geturl()


async def require_public_target(value: str) -> str:
    url = normalize_http_url(value)
    hostname = urlsplit(url).hostname
    if not hostname:
        raise UnsafeTargetError("The website host is invalid.")
    try:
        records = await asyncio.wait_for(
            asyncio.to_thread(
                socket.getaddrinfo,
                hostname,
                None,
                type=socket.SOCK_STREAM,
            ),
            timeout=5,
        )
    except (OSError, TimeoutError) as error:
        raise UnsafeTargetError("The website host could not be resolved.") from error

    addresses = {record[4][0] for record in records}
    if not addresses:
        raise UnsafeTargetError("The website host did not resolve to an IP address.")
    for address in addresses:
        try:
            if not ipaddress.ip_address(address).is_global:
                raise UnsafeTargetError("Private and non-public network targets are not allowed.")
        except ValueError as error:
            raise UnsafeTargetError("The website host resolved to an invalid IP address.") from error
    return url
