"""Bounded in-memory activity deduplication for Bot Framework retries.

Limitation: In-memory OrderedDict protects a single local bot instance only.
Multi-instance production deployments require PostgreSQL-backed deduplication (Module 19).
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict


class ActivityDeduplicator:
    """Thread-safe bounded LRU+TTL cache keyed by (tenant_id, conversation_id, activity_id)."""

    def __init__(self, *, max_entries: int = 1024, ttl_seconds: int = 3600) -> None:
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._seen: OrderedDict[tuple[str, str, str], float] = OrderedDict()
        self._lock = threading.Lock()

    def _evict_expired(self, now: float) -> None:
        cutoff = now - self._ttl_seconds
        expired_keys = [k for k, ts in self._seen.items() if ts < cutoff]
        for k in expired_keys:
            self._seen.pop(k, None)

    def check_and_mark(
        self,
        *,
        tenant_id: str,
        conversation_id: str,
        activity_id: str,
    ) -> bool:
        """Return True if activity is new and marked; False if duplicate."""
        key = (tenant_id or "unknown", conversation_id or "unknown", activity_id or "")
        if not key[2]:
            return True

        now = time.monotonic()
        with self._lock:
            self._evict_expired(now)
            if key in self._seen:
                self._seen.move_to_end(key)
                return False
            self._seen[key] = now
            while len(self._seen) > self._max_entries:
                self._seen.popitem(last=False)
            return True
