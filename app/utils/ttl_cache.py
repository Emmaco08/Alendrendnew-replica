"""Lightweight thread-safe in-process TTL cache to minimize Neon DB round-trips on warm serverless Lambdas."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

_LOCK = threading.Lock()
_STORE: dict[str, tuple[float, Any]] = {}


def _is_testing() -> bool:
    try:
        from flask import current_app
        return bool(current_app.config.get('TESTING'))
    except RuntimeError:
        return False


def ttl_get(key: str, default: Any = None) -> Any:
    """Return cached value if fresh, else default."""
    now = time.monotonic()
    with _LOCK:
        entry = _STORE.get(key)
        if entry is None:
            return default
        if now >= entry[0]:
            _STORE.pop(key, None)
            return default
        return entry[1]


def ttl_set(key: str, value: Any, ttl_seconds: float) -> Any:
    """Store value in TTL cache for ttl_seconds."""
    expires_at = time.monotonic() + max(0.5, float(ttl_seconds))
    with _LOCK:
        _STORE[key] = (expires_at, value)
    return value


def ttl_get_or_set(key: str, ttl_seconds: float, loader: Callable[[], Any]) -> Any:
    """Return cached value if fresh, else compute, store, and return. Bypassed in TESTING mode."""
    if _is_testing() or ttl_seconds <= 0:
        return loader()

    now = time.monotonic()
    with _LOCK:
        entry = _STORE.get(key)
        if entry is not None and entry[0] > now:
            return entry[1]

    val = loader()
    with _LOCK:
        _STORE[key] = (time.monotonic() + ttl_seconds, val)
    return val


def ttl_invalidate(*keys: str) -> None:
    """Invalidate specific keys (or all keys if none passed)."""
    with _LOCK:
        if not keys:
            _STORE.clear()
            return
        for k in keys:
            _STORE.pop(k, None)
