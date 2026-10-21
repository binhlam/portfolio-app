"""Visitor identity at the existing public-edge/private-proxy boundary."""

from ipaddress import ip_address
from urllib.parse import urlsplit

import httpx


def public_ip(value: str) -> str | None:
    try:
        address = ip_address(value.strip())
        return str(address) if address.is_global else None
    except ValueError:
        return None


def visitor_ip(request) -> str | None:
    # Local browser previews must not become production visitor records.
    for url in (str(request.url), request.headers.get("origin", "")):
        try:
            hostname = urlsplit(url).hostname
        except ValueError:
            continue
        if hostname in {"localhost", "127.0.0.1", "::1"}:
            return None
    # The two Nginx hops append their peers. Work backwards past private hops,
    # ignoring client-supplied entries to the left of the observed public peer.
    forwarded = request.headers.get("x-forwarded-for", "")
    for candidate in reversed(forwarded.split(",")):
        if address := public_ip(candidate):
            return address
    return public_ip(request.client.host) if request.client else None


async def get_country_from_ip(ip: str) -> str:
    if not public_ip(ip):
        return "Local"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"http://ip-api.com/json/{ip}", timeout=2.0)
            country = response.json().get("country")
            return country[:100] if isinstance(country, str) and country else "Unknown"
    except Exception:
        return "Unknown"
