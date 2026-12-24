"""Outbound HTTP to addresses somebody else chose.

A podcast feed URL is typed in by a user, and the audio and cover URLs inside it
are written by whoever runs the feed. This service sits on the cluster network,
so fetching those unchecked would let any signed-in user read internal services
through it. :class:`GuardedTransport` refuses every host that resolves to a
non-public address. httpx calls the transport once per redirect hop, so a public
URL that redirects inwards is refused as well.

What remains is DNS rebinding in the instant between this lookup and httpx's own.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket

import httpx


class BlockedAddress(httpx.ConnectError):
    """The host is not on the public internet. A ``ConnectError`` so that every
    caller's existing "upstream unreachable" handling covers it."""


class TooLarge(httpx.HTTPError):
    """The body exceeded the caller's limit."""


def is_public(ip: str) -> bool:
    try:
        address = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    address = mapped or address
    return address.is_global and not address.is_multicast


async def assert_public(host: str) -> None:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as err:
        raise BlockedAddress(f"Cannot resolve {host}") from err
    if not infos or not all(is_public(info[4][0]) for info in infos):
        raise BlockedAddress(f"{host} is not a public address")


class GuardedTransport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await assert_public(request.url.host)
        return await super().handle_async_request(request)


async def get_limited(client: httpx.AsyncClient, url: str, limit: int) -> tuple[bytes, str]:
    """GET ``url`` and return ``(body, content type)``, giving up past ``limit`` bytes."""
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > limit:
                raise TooLarge(f"Response is larger than {limit} bytes")
        kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
        return bytes(body), kind
