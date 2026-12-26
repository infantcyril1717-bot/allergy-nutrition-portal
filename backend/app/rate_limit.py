"""In-memory thread-safe rate limiting and login throttling for auth endpoints.

Designed for single-worker deployments (e.g., Render Free tier). For multi-worker
or horizontally scaled production environments, replace the backing store with
a shared store such as Redis.
"""
from collections import deque
from dataclasses import dataclass
import os
import threading
import time
from typing import Deque

from fastapi import Request


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass
class RateLimitDecision:
    allowed: bool
    retry_after: int = 0


class AuthRateLimiter:
    """Sliding-window IP limiter plus per-account failed-login backoff."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, Deque[float]] = {}
        self._failed_logins: dict[str, Deque[float]] = {}
        self._lockouts: dict[str, float] = {}

    @property
    def enabled(self) -> bool:
        return _bool_env("RATE_LIMIT_ENABLED", True)

    @property
    def register_limit(self) -> int:
        return _int_env("AUTH_REGISTER_LIMIT", 10)

    @property
    def register_window_seconds(self) -> int:
        return _int_env("AUTH_REGISTER_WINDOW_SECONDS", 900)

    @property
    def login_limit(self) -> int:
        return _int_env("AUTH_LOGIN_LIMIT", 20)

    @property
    def login_window_seconds(self) -> int:
        return _int_env("AUTH_LOGIN_WINDOW_SECONDS", 300)

    @property
    def failed_login_threshold(self) -> int:
        return _int_env("LOGIN_LOCKOUT_THRESHOLD", 5)

    @property
    def failed_login_window_seconds(self) -> int:
        return _int_env("LOGIN_FAILURE_WINDOW_SECONDS", 900)

    @property
    def lockout_seconds(self) -> int:
        return _int_env("LOGIN_LOCKOUT_SECONDS", 900)

    def reset(self) -> None:
        """Clear all counters (intended for isolated automated tests)."""
        with self._lock:
            self._hits.clear()
            self._failed_logins.clear()
            self._lockouts.clear()

    def _prune(self, bucket: Deque[float], cutoff: float) -> None:
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _consume(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        if not self.enabled:
            return RateLimitDecision(allowed=True)
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            self._prune(bucket, cutoff)
            if len(bucket) >= limit:
                retry = max(1, int(round((bucket[0] + window_seconds) - now)))
                return RateLimitDecision(allowed=False, retry_after=retry)
            bucket.append(now)
            return RateLimitDecision(allowed=True)

    def check_register(self, client_ip: str) -> RateLimitDecision:
        return self._consume(
            f"register:{client_ip}",
            limit=self.register_limit,
            window_seconds=self.register_window_seconds,
        )

    def check_login(self, client_ip: str, email_key: str) -> RateLimitDecision:
        if not self.enabled:
            return RateLimitDecision(allowed=True)
        now = time.monotonic()
        with self._lock:
            locked_until = self._lockouts.get(email_key)
            if locked_until and locked_until > now:
                return RateLimitDecision(allowed=False, retry_after=max(1, int(round(locked_until - now))))
            if locked_until is not None:
                self._lockouts.pop(email_key, None)
        return self._consume(
            f"login:{client_ip}",
            limit=self.login_limit,
            window_seconds=self.login_window_seconds,
        )

    def record_login_failure(self, email_key: str) -> RateLimitDecision:
        if not self.enabled:
            return RateLimitDecision(allowed=True)
        now = time.monotonic()
        cutoff = now - self.failed_login_window_seconds
        with self._lock:
            bucket = self._failed_logins.setdefault(email_key, deque())
            self._prune(bucket, cutoff)
            bucket.append(now)
            if len(bucket) >= self.failed_login_threshold:
                until = now + self.lockout_seconds
                self._lockouts[email_key] = until
                bucket.clear()
                return RateLimitDecision(allowed=False, retry_after=self.lockout_seconds)
            return RateLimitDecision(allowed=True)

    def clear_login_failures(self, email_key: str) -> None:
        with self._lock:
            self._failed_logins.pop(email_key, None)
            self._lockouts.pop(email_key, None)


def get_client_ip(request: Request) -> str:
    """Resolve client IP safely, trusting X-Forwarded-For only when configured."""
    trust_proxy = _bool_env("TRUST_PROXY_HEADERS", False)
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


auth_rate_limiter = AuthRateLimiter()
