"""Sliding-window in-memory rate limiter."""

from collections import deque
from dataclasses import dataclass, field
from math import ceil
from threading import Lock

from app.core.clock import Clock, SystemClock

_CLEANUP_INTERVAL_SECONDS = 60


@dataclass
class _RateLimitWindow:
    timestamps: deque[float] = field(default_factory=deque)
    expires_at: float = 0.0


class InMemoryRateLimiter:
    """Sliding-window in-memory rate limiter."""

    def __init__(self, clock: Clock | None = None) -> None:
        self.clock: Clock = clock or SystemClock()
        self._requests: dict[str, _RateLimitWindow] = {}
        self._next_cleanup = float("-inf")
        self._lock = Lock()

    def check_rate_limit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Check if request for key is permitted under limit within window_seconds.

        Each key uses its configured window duration across calls.

        Returns:
            (allowed: bool, retry_after: int)
        """
        with self._lock:
            now = self.clock.now().timestamp()
            window_start = now - window_seconds
            if now >= self._next_cleanup:
                self._requests = {
                    active_key: window
                    for active_key, window in self._requests.items()
                    if window.expires_at > now
                }
                self._next_cleanup = now + _CLEANUP_INTERVAL_SECONDS

            window = self._requests.get(key)
            if window is None:
                window = _RateLimitWindow()
                self._requests[key] = window
            timestamps = window.timestamps

            # Prune timestamps outside current window
            while timestamps and timestamps[0] <= window_start:
                timestamps.popleft()

            if len(timestamps) >= limit:
                # Oldest timestamp + window_seconds gives the earliest time next request is allowed
                oldest = timestamps[0]
                retry_after = max(1, ceil(oldest + window_seconds - now))
                return False, retry_after

            # Record this request
            timestamps.append(now)
            window.expires_at = now + window_seconds
            return True, 0

    def reset(self) -> None:
        """Clear all rate limit tracking."""
        with self._lock:
            self._requests.clear()
            self._next_cleanup = float("-inf")
