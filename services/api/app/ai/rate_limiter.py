from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
import threading
import time

from app.core.errors import AiBusyError, AiRateLimitedError

DEFAULT_MAX_ATTEMPTS_PER_WINDOW = 5
DEFAULT_WINDOW_SECONDS = 60.0


class LocalAiRateLimiter:
    """Process-local, thread-safe guard capping concurrency and rolling window attempts."""

    def __init__(
        self,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS_PER_WINDOW,
        window_seconds: float = DEFAULT_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        max_concurrent: int = 1,
    ) -> None:
        self._max_concurrent = max_concurrent
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._in_flight = 0
        self._attempt_timestamps: deque[float] = deque()

    def _prune(self, now: float) -> None:
        cutoff = now - self._window_seconds
        while self._attempt_timestamps and self._attempt_timestamps[0] <= cutoff:
            self._attempt_timestamps.popleft()

    @contextmanager
    def acquire(self) -> Iterator[None]:
        """Acquire exclusive generation slot and consume one rolling-window attempt."""
        with self._lock:
            if self._in_flight >= self._max_concurrent:
                raise AiBusyError()
            now = self._clock()
            self._prune(now)
            if len(self._attempt_timestamps) >= self._max_attempts:
                raise AiRateLimitedError()
            self._in_flight += 1
            self._attempt_timestamps.append(now)

        try:
            yield
        finally:
            with self._lock:
                self._in_flight = max(0, self._in_flight - 1)

    def reset(self) -> None:
        """Clear local window history (intended for isolated test cleanup)."""
        with self._lock:
            self._in_flight = 0
            self._attempt_timestamps.clear()


_DEFAULT_AI_RATE_LIMITER = LocalAiRateLimiter()
# Head office and every store may be talking to the assistant at once; the daily quota still caps the total.
_CHAT_RATE_LIMITER = LocalAiRateLimiter(max_attempts=30, max_concurrent=4)


def get_ai_rate_limiter() -> LocalAiRateLimiter:
    """FastAPI dependency returning the process-local AI generation guard."""
    return _DEFAULT_AI_RATE_LIMITER


def get_ai_chat_rate_limiter() -> LocalAiRateLimiter:
    """Guard for streamed conversations."""
    return _CHAT_RATE_LIMITER
