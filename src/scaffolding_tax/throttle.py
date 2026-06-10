"""Client-side rate limiting + patient 429 handling.

Low-tier Anthropic orgs get e.g. 5 requests/minute. Without a client-side
throttle, any parallelism turns the benchmark into a 429 generator and the
"results" measure your billing tier, not the architectures. The RateLimiter
keeps the harness under the org budget; patient_create additionally honors
retry-after when a 429 slips through (shared windows, output-token limits).
"""

from __future__ import annotations

import random
import threading
import time
from collections import deque


class RateLimiter:
    """Token-bucket over a 60s rolling window, shared across worker threads."""

    def __init__(self, rpm: int) -> None:
        self.rpm = rpm
        self._lock = threading.Lock()
        self._stamps: deque[float] = deque()

    def acquire(self) -> None:
        if not self.rpm:
            return
        while True:
            with self._lock:
                now = time.monotonic()
                while self._stamps and now - self._stamps[0] >= 60.0:
                    self._stamps.popleft()
                if len(self._stamps) < self.rpm:
                    self._stamps.append(now)
                    return
                wait = 60.0 - (now - self._stamps[0]) + 0.05
            time.sleep(min(wait, 60.0))


def patient_create(client, kwargs: dict, limiter: RateLimiter | None, attempts: int = 8):
    """messages.create with RPM throttling and retry-after-honoring 429 retries.

    The SDK's built-in backoff gives up too quickly when the org window is a
    full minute; here we wait what the server asks (capped at 90s/attempt).
    """
    import anthropic

    last: Exception | None = None
    for _ in range(attempts):
        if limiter:
            limiter.acquire()
        try:
            return client.messages.create(**kwargs)
        except anthropic.RateLimitError as e:
            last = e
            try:
                retry_after = float(e.response.headers.get("retry-after", "20"))
            except (TypeError, ValueError):
                retry_after = 20.0
            time.sleep(min(retry_after, 90.0) + random.uniform(0.1, 2.0))
    raise last  # type: ignore[misc]
