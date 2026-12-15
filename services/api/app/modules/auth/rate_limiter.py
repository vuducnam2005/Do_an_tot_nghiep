from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Callable
import threading
import time

from app.core.errors import AuthRateLimitedError

DEFAULT_MAX_LOGIN_FAILURES = 5
DEFAULT_MAX_IP_FAILURES = 30
DEFAULT_LOGIN_WINDOW_SECONDS = 15 * 60.0
DEFAULT_MAX_TRACKED_KEYS = 2048


class LocalLoginRateLimiter:
    """Process-local, bounded, thread-safe failed-login guard with separate account and IP buckets.

    Prevents LRU eviction of an active username lockout by spraying random fake usernames.
    Note: Guards a single FastAPI worker process only; not a distributed rate limiter.
    """

    def __init__(
        self,
        *,
        max_failures: int = DEFAULT_MAX_LOGIN_FAILURES,
        max_ip_failures: int = DEFAULT_MAX_IP_FAILURES,
        window_seconds: float = DEFAULT_LOGIN_WINDOW_SECONDS,
        max_tracked_keys: int = DEFAULT_MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_failures = max_failures
        self._max_ip_failures = max_ip_failures
        self._window_seconds = window_seconds
        self._max_tracked_keys = max_tracked_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._ip_failures: OrderedDict[str, deque[float]] = OrderedDict()

    def _prune_map_key(
        self,
        mapping: OrderedDict[object, deque[float]],
        key: object,
        now: float,
    ) -> deque[float] | None:
        bucket = mapping.get(key)
        if bucket is None:
            return None
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            del mapping[key]
            return None
        return bucket

    def _prune_all_expired(
        self,
        mapping: OrderedDict[object, deque[float]],
        now: float,
    ) -> None:
        for existing_key in list(mapping.keys()):
            self._prune_map_key(mapping, existing_key, now)

    def _record_in_map(
        self,
        mapping: OrderedDict[object, deque[float]],
        key: object,
        now: float,
        limit: int,
    ) -> None:
        bucket = self._prune_map_key(mapping, key, now)
        if bucket is None:
            if len(mapping) >= self._max_tracked_keys:
                self._prune_all_expired(mapping, now)
            if len(mapping) >= self._max_tracked_keys:
                # Prefer evicting an unlocked entry before dropping an active lockout record.
                evict_key = next(
                    (k for k, b in mapping.items() if len(b) < limit),
                    None,
                )
                if evict_key is not None:
                    del mapping[evict_key]
                else:
                    mapping.popitem(last=False)
            bucket = deque()
            mapping[key] = bucket
        else:
            mapping.move_to_end(key, last=True)
        bucket.append(now)

    def check_allowed(self, username: str, client_ip: str) -> None:
        """Raise 429 AUTH_RATE_LIMITED if the (username, client_ip) or aggregate IP bucket is throttled."""
        norm_ip = client_ip or "unknown"
        key = (username, norm_ip)
        with self._lock:
            now = self._clock()
            ip_bucket = self._prune_map_key(self._ip_failures, norm_ip, now)  # type: ignore[arg-type]
            if ip_bucket is not None and len(ip_bucket) >= self._max_ip_failures:
                raise AuthRateLimitedError()
            bucket = self._prune_map_key(self._failures, key, now)  # type: ignore[arg-type]
            if bucket is not None and len(bucket) >= self._max_failures:
                raise AuthRateLimitedError()

    def record_failure(self, username: str, client_ip: str) -> None:
        """Record one failed attempt in both the (username, IP) and per-IP aggregate buckets."""
        norm_ip = client_ip or "unknown"
        key = (username, norm_ip)
        with self._lock:
            now = self._clock()
            self._record_in_map(self._failures, key, now, self._max_failures)  # type: ignore[arg-type]
            if norm_ip not in {"unknown"}:
                self._record_in_map(self._ip_failures, norm_ip, now, self._max_ip_failures)  # type: ignore[arg-type]

    def clear_key(self, username: str, client_ip: str) -> None:
        """Clear prior failure history for a key after successful authentication."""
        key = (username, client_ip or "unknown")
        with self._lock:
            self._failures.pop(key, None)

    def reset(self) -> None:
        """Clear all failure buckets (intended for isolated test cleanup)."""
        with self._lock:
            self._failures.clear()
            self._ip_failures.clear()


_DEFAULT_LOGIN_RATE_LIMITER = LocalLoginRateLimiter()


def get_login_rate_limiter() -> LocalLoginRateLimiter:
    """FastAPI dependency returning the process-local login brute-force guard."""
    return _DEFAULT_LOGIN_RATE_LIMITER
