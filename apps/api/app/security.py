"""Authentication roles and rate limiting for mutating endpoints.

Roles:
  admin  - dataset import, outcome scoring (separate from judge access)
  judge  - start runs, submit shock events (bounded permissions)
When REQUIRE_AUTH is false (local development) every caller is treated as a local operator.
"""
from __future__ import annotations

import hmac
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request

from app.config import get_settings


def _matches(given: str | None, expected: str | None) -> bool:
    return bool(given and expected and hmac.compare_digest(given, expected))


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float = 60.0) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "Too many requests; retry shortly."})
            q.append(now)


rate_limiter = RateLimiter()


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _role_for(key: str | None) -> str | None:
    s = get_settings()
    if _matches(key, s.admin_token):
        return "admin"
    if _matches(key, s.judge_token):
        return "judge"
    return None


def require_judge(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    """Judge or admin. The key is checked before the rate limit, and rejected attempts use a separate bucket.

    Behind the Vercel proxy, many visitors share one client address, so anonymous or invalid requests must
    not be able to use up the allowance of authorised judges.
    """
    s = get_settings()
    ip = _client_key(request)
    if not s.require_auth:
        rate_limiter.check(f"mut:{ip}", s.mutation_rate_limit_per_minute)
        return "local"
    role = _role_for(x_veridrift_key)
    if role is None:
        rate_limiter.check(f"denied:{ip}", s.mutation_rate_limit_per_minute)
        raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "A valid judge or admin key is required."})
    rate_limiter.check(f"mut:{role}:{ip}", s.mutation_rate_limit_per_minute)
    return role


def require_admin(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    s = get_settings()
    ip = _client_key(request)
    if not s.require_auth:
        rate_limiter.check(f"admin:{ip}", s.mutation_rate_limit_per_minute)
        return "local"
    if _role_for(x_veridrift_key) != "admin":
        rate_limiter.check(f"denied:{ip}", s.mutation_rate_limit_per_minute)
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "Admin key required for this operation."})
    rate_limiter.check(f"admin:{ip}", s.mutation_rate_limit_per_minute)
    return "admin"


def resolve_role(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    """Role for the presented key without requiring one: admin | judge | public (auth on) or local (auth off).

    Lets the web UI confirm an access key before using it. Rejected keys count against the per-address
    'denied' bucket, so the endpoint cannot be used to guess tokens quickly.
    """
    s = get_settings()
    if not s.require_auth:
        return "local"
    role = _role_for(x_veridrift_key)
    if x_veridrift_key and role is None:
        rate_limiter.check(f"denied:{_client_key(request)}", s.mutation_rate_limit_per_minute)
        return "invalid"
    return role or "public"


JudgeDep = Depends(require_judge)
AdminDep = Depends(require_admin)
