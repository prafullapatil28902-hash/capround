"""
Lightweight, dependency-free, in-process rate limiter for FastAPI.

A sliding-window counter keyed by (bucket, client-ip) protects the sensitive
endpoints (login, registration, prediction, exports) from brute-force and abuse.
It is intentionally stdlib-only — consistent with the rest of this backend
(PBKDF2, sqlite3) — and adds no new package to the deployment.

Scope / limitations
--------------------
* Counters live in this process's memory. For a single Uvicorn worker (the
  current localhost / small-pilot deployment) this is exact. Across multiple
  workers each worker holds its own window, so the effective limit is
  ``limit * workers`` — fine as a safety throttle, but a shared store (Redis)
  is the upgrade path once horizontally scaled. This is documented, not hidden.
* Client IP honours X-Forwarded-For only when CAP_TRUST_PROXY is set, so a
  spoofed header cannot dodge limits on a directly-exposed server.

Usage::

    from app.ratelimit import rate_limiter
    @app.post("/api/auth/login", dependencies=[Depends(rate_limiter("login"))])
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from . import config

# bucket -> { ip -> deque[timestamps] }
_HITS: dict[str, dict[str, deque]] = defaultdict(lambda: defaultdict(deque))
_LOCK = threading.Lock()

# Opportunistic cleanup cadence so idle IP entries don't accumulate forever.
_last_sweep = 0.0
_SWEEP_EVERY = 300.0  # seconds


def client_ip(request: Request) -> str:
    """Best-effort client IP. Behind a trusted proxy use the first hop in
    X-Forwarded-For; otherwise the direct socket peer."""
    if config.TRUST_PROXY:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        real = request.headers.get("x-real-ip")
        if real:
            return real.strip()
    return request.client.host if request.client else "unknown"


def _sweep(now: float) -> None:
    """Drop empty per-IP deques across all buckets (cheap, runs rarely)."""
    global _last_sweep
    if now - _last_sweep < _SWEEP_EVERY:
        return
    _last_sweep = now
    for bucket, ips in list(_HITS.items()):
        for ip, dq in list(ips.items()):
            if not dq or dq[-1] < now - 3600:
                ips.pop(ip, None)


def _check(bucket: str, ip: str, limit: int, window: int) -> tuple[bool, int]:
    """Record a hit and decide if it is allowed. Returns (allowed, retry_after)."""
    now = time.time()
    cutoff = now - window
    with _LOCK:
        _sweep(now)
        dq = _HITS[bucket][ip]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = int(dq[0] + window - now) + 1
            return False, max(retry_after, 1)
        dq.append(now)
        return True, 0


def rate_limiter(bucket: str):
    """Build a FastAPI dependency that enforces the configured limit for
    ``bucket`` per client IP. Returns 429 with a Retry-After header when
    exceeded. A no-op when CAP_RATE_LIMIT_ENABLED is off."""
    limit, window = config.RATE_LIMITS[bucket]

    async def dependency(request: Request) -> None:
        if not config.RATE_LIMIT_ENABLED:
            return
        ip = client_ip(request)
        allowed, retry_after = _check(bucket, ip, limit, window)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=(f"Too many requests. Please wait {retry_after}s and try "
                        f"again."),
                headers={"Retry-After": str(retry_after)},
            )

    return dependency


def reset() -> None:
    """Clear all counters (used by tests)."""
    with _LOCK:
        _HITS.clear()
