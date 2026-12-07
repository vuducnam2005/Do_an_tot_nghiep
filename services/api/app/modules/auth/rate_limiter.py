from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Callable
import threading
import time

from app.core.errors import AuthRateLimitedError

DEFAULT_MAX_LOGIN_FAILURES = 5
DEFAULT_LOGIN_WINDOW_SECONDS = 15 * 60.0
DEFAULT_MAX_TRACKED_KEYS = 2048


class LocalLoginRateLimiter:
    """Process-local, bounded, thread-safe failed-login guard (max 5 failures / 15m).

    Note: Guards a single FastAPI worker process only; not a distributed rate limiter.
    """

    def __init__(
        self,
        *,
        max_failures: int = DEFAULT_MAX_LOGIN_FAILURES,
        window_seconds: float = DEFAULT_LOGIN_WINDOW_SECONDS,
        max_tracked_keys: int = DEFAULT_MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_failures = max_failures
        self._window_seconds = window_seconds
        self._max_tracked_keys = max_tracked_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def _prune_key(self, key: tuple[str, str], now: float) -> deque[float] | None:
        bucket = self._failures.get(key)
        if bucket is None:
            return None
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            del self._failures[key]
            return None
        return bucket

    def _prune_all_expired(self, now: float) -> None:
        for existing_key in list(self._failures.keys()):
            self._prune_key(existing_key, now)

    def check_allowed(self, username: str, client_ip: str) -> None:
        """Raise 429 AUTH_RATE_LIMITED if the (username, client_ip) key is currently throttled."""
        key = (username, client_ip or "unknown")
        with self._lock:
            now = self._clock()
            bucket = self._prune_key(key, now)
            if bucket is not None and len(bucket) >= self._max_failures:
                raise AuthRateLimitedError()

    def record_failure(self, username: str, client_ip: str) -> None:
        """Record one failed login attempt while keeping tracked keys strictly bounded."""
        key = (username, client_ip or "unknown")
        with self._lock:
            now = self._clock()
            bucket = self._prune_key(key, now)
            if bucket is None:
                if len(self._failures) >= self._max_tracked_keys:
                    self._prune_all_expired(now)
                while len(self._failures) >= self._max_tracked_keys:
                    self._failures.popitem(last=False)
                bucket = deque()
                self._failures[key] = bucket
            else:
                self._failures.move_to_end(key, last=True)
            bucket.append(now)

    def clear_key(self, username: str, client_ip: str) -> None:
        """Clear prior failure history for a key after successful authentication."""
        key = (username, client_ip or "unknown")
        with self._lock:
            self._failures.pop(key, None)

    def reset(self) -> None:
        """Clear all failure buckets (intended for isolated test cleanup)."""
        with self._lock:
            self._failures.clear()


_DEFAULT_LOGIN_RATE_LIMITER = LocalLoginRateLimiter()


def get_login_rate_limiter() -> LocalLoginRateLimiter:
    """FastAPI dependency returning the process-local login brute-force guard."""
    return _DEFAULT_LOGIN_RATE_LIMITER
