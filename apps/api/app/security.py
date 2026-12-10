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


def require_judge(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    s = get_settings()
    rate_limiter.check(f"mut:{_client_key(request)}", s.mutation_rate_limit_per_minute)
    if not s.require_auth:
        return "local"
    if _matches(x_veridrift_key, s.admin_token):
        return "admin"
    if _matches(x_veridrift_key, s.judge_token):
        return "judge"
    raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "A valid judge or admin key is required."})


def require_admin(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    s = get_settings()
    rate_limiter.check(f"admin:{_client_key(request)}", s.mutation_rate_limit_per_minute)
    if not s.require_auth:
        return "local"
    if _matches(x_veridrift_key, s.admin_token):
        return "admin"
    raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "Admin key required for this operation."})


def resolve_role(request: Request, x_veridrift_key: str | None = Header(default=None)) -> str:
    """Role for the presented key without requiring one: admin | judge | public (auth on) or local (auth off).

    Lets the web UI confirm an access key before using it. Attempts that present a key are rate limited
    like mutations so the endpoint cannot be used to guess tokens quickly.
    """
    s = get_settings()
    if not s.require_auth:
        return "local"
    if x_veridrift_key:
        rate_limiter.check(f"role:{_client_key(request)}", s.mutation_rate_limit_per_minute)
    if _matches(x_veridrift_key, s.admin_token):
        return "admin"
    if _matches(x_veridrift_key, s.judge_token):
        return "judge"
    return "invalid" if x_veridrift_key else "public"


JudgeDep = Depends(require_judge)
AdminDep = Depends(require_admin)
