"""SSRF protection guard blocking private/local/reserved addresses (Part G1)."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlparse

from backend.core.errors import NovaOSError

ALLOWED_SCHEMES = frozenset({"http", "https"})
BLOCKED_HOSTNAMES = frozenset({"localhost", "localhost.localdomain", "metadata.google.internal"})


class SSRFBlockedError(NovaOSError):
    """Raised when an agent-supplied URL targets a private, local, or disallowed address."""


ResolverFn = Callable[[str], list[str]]


def _default_resolve(hostname: str) -> list[str]:
    infos = socket.getaddrinfo(hostname, None)
    return list({str(info[4][0]) for info in infos if info[4]})


def _is_forbidden_ip(raw_ip: str) -> bool:
    ip = ipaddress.ip_address(raw_ip)
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_safe_url(
    url: str,
    *,
    resolver: ResolverFn = _default_resolve,
    allowed_domains: set[str] | None = None,
) -> str:
    """Validate URL scheme, domain allowlist (if given), and reject private/loopback IPs."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise SSRFBlockedError(f"Scheme '{parsed.scheme}' is not allowed (http/https only).")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFBlockedError("URL is missing a hostname.")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local"):
        raise SSRFBlockedError(f"Blocked internal hostname: '{hostname}'.")

    if allowed_domains is not None:
        normalized_allowed = {d.lower().lstrip(".") for d in allowed_domains}
        if not any(hostname == d or hostname.endswith(f".{d}") for d in normalized_allowed):
            raise SSRFBlockedError(f"Domain '{hostname}' is not in allowed_domains for this task.")

    # Direct IP literal check
    try:
        if _is_forbidden_ip(hostname):
            raise SSRFBlockedError(f"Blocked non-public IP literal: '{hostname}'.")
        return url
    except ValueError:
        pass

    # DNS resolution check (catches domains pointing at 127.0.0.1 / 169.254.169.254 / RFC1918)
    try:
        resolved_ips = resolver(hostname)
    except OSError as exc:
        raise SSRFBlockedError(f"Could not resolve hostname '{hostname}': {exc}") from exc

    if not resolved_ips:
        raise SSRFBlockedError(f"Hostname '{hostname}' did not resolve to any address.")

    for ip_str in resolved_ips:
        if _is_forbidden_ip(ip_str):
            raise SSRFBlockedError(
                f"Hostname '{hostname}' resolved to forbidden non-public IP '{ip_str}'."
            )
    return url
