"""Lightweight sliding-window in-memory IP rate limiter with bounded key eviction."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

MAX_TRACKED_KEYS = 2000


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune_stale(self, now: float) -> None:
        cutoff = now - self.window_seconds
        stale_keys = [k for k, dq in self._hits.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            del self._hits[k]
        # Hard cap to guarantee bounded RAM on 512MB Render Free
        while len(self._hits) > MAX_TRACKED_KEYS:
            oldest_key = next(iter(self._hits))
            del self._hits[oldest_key]

    def check(self, key: str) -> None:
        now = time.monotonic()
        if len(self._hits) >= 200:
            self._prune_stale(now)
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=429,
                detail="Bạn gửi yêu cầu quá nhanh. Vui lòng thử lại sau giây lát.",
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


def client_ip(request: Request) -> str:
    """Use rightmost proxy-appended IP or direct socket host to resist X-Forwarded-For spoofing."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else "unknown"
