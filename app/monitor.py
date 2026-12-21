import asyncio
import ipaddress
import os
import socket
import time
from urllib.parse import urlsplit

import httpx


def normalize_url(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 2048 or any(
        c.isspace() or ord(c) < 32 or c in "\\?#@" for c in value
    ):
        raise ValueError("Enter a public site without credentials, query or fragment.")
    if "://" not in value:
        value = "https://" + value
    try:
        parts = urlsplit(value)
        url = httpx.URL(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname
                or parts.port not in (None, 443 if parts.scheme == "https" else 80)
                or "%" in parts.netloc or not url.host):
            raise ValueError
    except (ValueError, httpx.InvalidURL) as exc:
        raise ValueError("Use HTTP or HTTPS with its default port.") from exc
    return str(url)


async def public_addresses(url: httpx.URL):
    host = url.raw_host.decode("ascii")
    port = 443 if url.scheme == "https" else 80
    records = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    )
    addresses = list(dict.fromkeys(r[4][0] for r in records))
    if not addresses:
        raise OSError("No DNS records")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour
                                        or ip in ipaddress.ip_network("64:ff9b::/96")))):
            raise ValueError("Only public internet addresses are allowed.")
    return sorted(addresses, key=lambda addr: ":" in addr)


async def request_status(url: httpx.URL):
    addresses = await public_addresses(url)
    # Keep the Compose failure demonstration, never use an arbitrary system proxy.
    proxy = "http://127.0.0.1:1"
    simulate = url.scheme == "https" and os.getenv("HTTPS_PROXY") == proxy
    async with httpx.AsyncClient(
        trust_env=False, proxy=proxy if simulate else None, follow_redirects=False
    ) as client:
        for address in addresses:
            try:
                # Pin the validated IP while preserving virtual hosting and TLS checks.
                async with client.stream(
                    "GET", url.copy_with(host=address),
                    headers={"Host": url.netloc.decode("ascii")},
                    extensions={"sni_hostname": url.raw_host.decode("ascii")},
                ) as response:
                    return response.status_code
            except httpx.ConnectError:
                if simulate or address == addresses[-1]:
                    raise


async def check_website(url: str):
    start = time.perf_counter()
    try:
        async with asyncio.timeout(10):
            code = await request_status(httpx.URL(normalize_url(url)))
        return {
            "url": url, "status": "UP" if code < 400 else "DOWN",
            "status_code": code,
            "response_time_ms": round((time.perf_counter() - start) * 1000, 2),
        }
    except (httpx.HTTPError, OSError, ValueError) as error:
        return {
            "url": url, "status": "DOWN", "status_code": None,
            "response_time_ms": None, "error": type(error).__name__,
        }
