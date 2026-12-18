"""A small in-memory rate limiter, per visitor IP.

Good enough for one Render instance. If the API ever runs on several instances,
move this to a shared store (e.g. Redis) so the limit holds across them.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


def client_ip(request: Request) -> str:
    # Render and Vercel put the real visitor IP first in X-Forwarded-For.
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, label: str):
        self.limit, self.window, self.label = limit, window_seconds, label
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, request: Request) -> None:
        now = time.monotonic()
        key = client_ip(request)
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(self.window - (now - q[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail=f"Too many {self.label} requests. Try again in {retry} seconds.",
                    headers={"Retry-After": str(retry)},
                )
            q.append(now)
            if len(self.hits) > 10_000:  # forget idle visitors so memory stays bounded
                for k in [k for k, v in self.hits.items() if not v or now - v[-1] > self.window]:
                    del self.hits[k]
