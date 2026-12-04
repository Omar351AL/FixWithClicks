"""Validation of administrator-configured provider endpoints (SSRF protection).

A custom base URL makes the server send requests to an address chosen by an
administrator. To prevent that from being used to reach internal services on the host
or its network, endpoints must:

* use HTTPS (plain HTTP only when private endpoints are explicitly allowed);
* carry no credentials, query or fragment;
* resolve only to public IP addresses - loopback, private, link-local, multicast,
  reserved and unspecified ranges are refused unless
  ``FWC_ALLOW_PRIVATE_PROVIDER_ENDPOINTS=true`` (intended for local development with
  servers such as Ollama).

Resolution is checked when the configuration is saved and again before each request,
which narrows DNS-rebinding windows. HTTP redirects are never followed by providers.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

from app.ai.providers.base import ProviderError, ProviderErrorKind


def _fail(message: str) -> ProviderError:
    return ProviderError(ProviderErrorKind.CONFIGURATION, message)


def normalise_base_url(url: str, *, allow_private: bool) -> str:
    """Syntactic validation; returns the URL without a trailing slash."""
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http"):
        raise _fail("Endpoint must start with https://")
    if parts.scheme == "http" and not allow_private:
        raise _fail("Endpoint must use HTTPS")
    if not parts.hostname:
        raise _fail("Endpoint has no host name")
    if parts.username or parts.password:
        raise _fail("Endpoint must not contain credentials; use the API key field")
    if parts.query or parts.fragment:
        raise _fail("Endpoint must not contain a query string or fragment")
    if len(url) > 300:
        raise _fail("Endpoint is too long")
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


async def ensure_public_endpoint(url: str, *, allow_private: bool) -> None:
    """Resolve the host and refuse non-public addresses (unless allowed)."""
    if allow_private:
        return
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise _fail(f"Cannot resolve endpoint host '{host}'") from exc
    addresses = {info[4][0] for info in infos}
    if not addresses:
        raise _fail(f"Endpoint host '{host}' has no addresses")
    blocked = sorted(a for a in addresses if not _is_public(a))
    if blocked:
        raise _fail(
            f"Endpoint host '{host}' resolves to a non-public address; private and local "
            "endpoints are disabled on this server"
        )
