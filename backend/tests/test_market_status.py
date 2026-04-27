import time
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

import app.market_status as ms


@pytest.fixture(autouse=True)
def clear_cache():
    """Reset module-level cache before each test."""
    ms._cache = None
    ms._cache_time = 0.0
    yield
    ms._cache = None
    ms._cache_time = 0.0


def _make_calendar(is_open: bool, next_open_iso: str, next_close_iso: str):
    cal = MagicMock()
    cal.is_open_on_minute.return_value = is_open
    cal.next_open.return_value = pd.Timestamp(next_open_iso)
    cal.previous_open.return_value = pd.Timestamp(next_open_iso)
    cal.next_close.return_value = pd.Timestamp(next_close_iso)
    return cal


class TestGetMarketStatus:
    def test_returns_open_when_market_open(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            result = ms.get_market_status()

        assert result["is_open"] is True
        assert result["status"] == "OPEN"
        assert "16:00" in result["next_close"]
        assert "09:30" in result["next_open"]

    def test_returns_closed_when_market_closed(self):
        cal = _make_calendar(
            is_open=False,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-29 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            result = ms.get_market_status()

        assert result["is_open"] is False
        assert result["status"] == "CLOSED"

    def test_result_is_cached(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            ms.get_market_status()
            ms.get_market_status()

        # is_open_on_minute only called once — second call used cache
        assert cal.is_open_on_minute.call_count == 1

    def test_cache_expires_after_ttl(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            ms.get_market_status()
            ms._cache_time = time.monotonic() - ms._CACHE_TTL - 1  # expire cache
            ms.get_market_status()

        assert cal.is_open_on_minute.call_count == 2
