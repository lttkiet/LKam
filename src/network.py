"""Network discovery helpers for Wi-Fi LAN URLs."""

from __future__ import annotations

import socket
import threading
import time

_CACHE_TTL_SECONDS = 10.0
_cache_lock = threading.Lock()
_cached_ips: list[str] = []
_cached_at: float = 0.0


def _detect_lan_ips() -> list[str]:
    ips: list[str] = []

    # Primary outbound interface guess (does not send packets).
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            primary = sock.getsockname()[0]
            if primary and not primary.startswith("127."):
                ips.append(primary)
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            addr = info[4][0]
            if addr and not addr.startswith("127.") and addr not in ips:
                ips.append(addr)
    except OSError:
        pass

    return ips


def get_lan_ips(force_refresh: bool = False) -> list[str]:
    """Return non-loopback IPv4 addresses for this host, best-guess primary first."""
    global _cached_ips, _cached_at
    now = time.monotonic()
    with _cache_lock:
        if not force_refresh and _cached_at and now - _cached_at < _CACHE_TTL_SECONDS:
            return list(_cached_ips)
        ips = _detect_lan_ips()
        _cached_ips = ips
        _cached_at = now
        return list(ips)
