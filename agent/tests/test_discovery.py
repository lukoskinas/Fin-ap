import time
from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery


def _mock_api():
    api = MagicMock()
    api.get_quote.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5},
        "META": {"symbol": "META", "price": 500.0, "percent_change": 0.3},
        "NFLX": {"symbol": "NFLX", "price": 600.0, "percent_change": -2.1},
    }.get(symbol)
    api.get_profile.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "name": "Tesla Inc", "sector": "Consumer Cyclical", "exchange": "NASDAQ"},
        "META": {"symbol": "META", "name": "Meta Platforms", "sector": "Technology", "exchange": "NASDAQ"},
        "NFLX": {"symbol": "NFLX", "name": "Netflix Inc", "sector": "Communication Services", "exchange": "NASDAQ"},
    }.get(symbol)
    return api


class TestDiscoveryRun:
    def test_filters_by_min_change(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA", "META", "NFLX"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        # TSLA: 3.5% > 1.0, META: 0.3% < 1.0, NFLX: -2.1% abs > 1.0
        symbols = [c["symbol"] for c in candidates]
        assert "TSLA" in symbols
        assert "NFLX" in symbols
        assert "META" not in symbols

    def test_excludes_held_symbols(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA", "META", "NFLX"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols={"TSLA"})
        symbols = [c["symbol"] for c in candidates]
        assert "TSLA" not in symbols

    def test_skips_symbols_with_no_quote(self):
        api = _mock_api()
        api.get_quote.side_effect = lambda symbol: None
        disc = Discovery(api, symbols=["TSLA"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert candidates == []

    def test_skips_symbols_with_api_error(self):
        api = _mock_api()
        api.get_quote.side_effect = ApiError("rate limited", 429)
        disc = Discovery(api, symbols=["TSLA"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert candidates == []

    def test_includes_profile_data(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert len(candidates) == 1
        assert candidates[0]["name"] == "Tesla Inc"
        assert candidates[0]["sector"] == "Consumer Cyclical"

    def test_profile_failure_still_includes_candidate(self):
        api = _mock_api()
        api.get_profile.side_effect = ApiError("not found", 404)
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert len(candidates) == 1
        assert candidates[0]["name"] == ""
        assert candidates[0]["sector"] == ""


class TestDiscoveryCooldown:
    def test_respects_cooldown(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)

        result1 = disc.maybe_run(held_symbols=set())
        assert result1 is not None
        assert len(result1) == 1

        result2 = disc.maybe_run(held_symbols=set())
        assert result2 is None

    def test_runs_after_cooldown_expires(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=1)

        result1 = disc.maybe_run(held_symbols=set())
        assert result1 is not None

        time.sleep(1.1)

        result2 = disc.maybe_run(held_symbols=set())
        assert result2 is not None

    def test_disabled_when_no_symbols(self):
        api = _mock_api()
        disc = Discovery(api, symbols=[], min_change=1.0, interval=900)
        result = disc.maybe_run(held_symbols=set())
        assert result is None
