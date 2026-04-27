import time

import exchange_calendars as xcals
import pandas as pd

_cache: dict | None = None
_cache_time: float = 0.0
_CACHE_TTL: float = 300.0  # 5 minutes


def get_market_status() -> dict:
    global _cache, _cache_time

    now = time.monotonic()
    if _cache is not None and (now - _cache_time) < _CACHE_TTL:
        return _cache

    cal = xcals.get_calendar("XNYS")
    ts = pd.Timestamp.now(tz="UTC")
    is_open = bool(cal.is_open_on_minute(ts))
    if is_open:
        next_open = cal.previous_open(ts).isoformat()
    else:
        next_open = cal.next_open(ts).isoformat()
    next_close = cal.next_close(ts).isoformat()

    _cache = {
        "is_open": is_open,
        "status": "OPEN" if is_open else "CLOSED",
        "next_open": next_open,
        "next_close": next_close,
    }
    _cache_time = now
    return _cache
