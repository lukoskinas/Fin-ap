import json
import os
import tempfile
import time
from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery


def _write_trending_file(tmpdir, symbols):
    """Write a trending JSON file with given symbols and return its path."""
    path = os.path.join(tmpdir, "trending.json")
    data = {
        "fetched_at": "2026-04-15T12:00:00Z",
        "source": "apewisdom/wallstreetbets",
        "tickers": [
            {"symbol": s, "mentions": 100 - i, "upvotes": 50, "rank": i + 1}
            for i, s in enumerate(symbols)
        ],
    }
    with open(path, "w") as f:
        json.dump(data, f)
    return path


def _mock_api():
    api = MagicMock()
    api.get_quote.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5},
        "META": {"symbol": "META", "price": 500.0, "percent_change": 0.3},
        "NFLX": {"symbol": "NFLX", "price": 600.0, "percent_change": -2.1},
        "GME": {"symbol": "GME", "price": 25.0, "percent_change": 8.0},
        "PLTR": {"symbol": "PLTR", "price": 40.0, "percent_change": 1.5},
        "AMD": {"symbol": "AMD", "price": 150.0, "percent_change": -4.0},
        "SOFI": {"symbol": "SOFI", "price": 10.0, "percent_change": 2.0},
    }.get(symbol)
    api.get_profile.side_effect = lambda symbol: {
        "TSLA": {"name": "Tesla Inc", "sector": "Consumer Cyclical"},
        "NFLX": {"name": "Netflix Inc", "sector": "Communication Services"},
        "GME": {"name": "GameStop", "sector": "Retail"},
        "PLTR": {"name": "Palantir", "sector": "Technology"},
        "AMD": {"name": "AMD Inc", "sector": "Semiconductors"},
        "SOFI": {"name": "SoFi Technologies", "sector": "Financial Services"},
    }.get(symbol)
    return api


class TestLoadSymbols:
    def test_loads_symbols_from_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["GME", "TSLA", "PLTR"])
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == ["GME", "TSLA", "PLTR"]

    def test_returns_empty_when_file_missing(self):
        disc = Discovery(_mock_api(), trending_file="/nonexistent/file.json", min_change=0.0, interval=900, max_candidates=10)
        symbols = disc._load_symbols()
        assert symbols == []

    def test_returns_empty_when_file_malformed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "bad.json")
            with open(path, "w") as f:
                f.write("not json")
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == []

    def test_returns_empty_when_tickers_key_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "empty.json")
            with open(path, "w") as f:
                json.dump({"source": "test"}, f)
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == []


class TestDiscoveryRun:
    def test_filters_by_min_change(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "META", "NFLX"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            symbols = [c["symbol"] for c in candidates]
            assert "TSLA" in symbols   # 3.5% > 1.0
            assert "NFLX" in symbols   # |-2.1%| > 1.0
            assert "META" not in symbols  # 0.3% < 1.0

    def test_excludes_held_symbols(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "META", "NFLX"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols={"TSLA"})
            symbols = [c["symbol"] for c in candidates]
            assert "TSLA" not in symbols

    def test_caps_at_max_candidates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "NFLX", "GME", "AMD", "PLTR", "SOFI"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=3)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) <= 3

    def test_sorts_by_abs_percent_change_descending(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "NFLX", "GME", "AMD", "PLTR", "SOFI"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            pct_changes = [abs(c["percent_change"]) for c in candidates]
            assert pct_changes == sorted(pct_changes, reverse=True)

    def test_skips_symbols_with_no_quote(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["UNKNOWN"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert candidates == []

    def test_skips_symbols_with_api_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            api.get_quote.side_effect = ApiError("rate limited", 429)
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert candidates == []

    def test_includes_profile_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) == 1
            assert candidates[0]["name"] == "Tesla Inc"
            assert candidates[0]["sector"] == "Consumer Cyclical"

    def test_profile_failure_still_includes_candidate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            api.get_profile.side_effect = ApiError("not found", 404)
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) == 1
            assert candidates[0]["name"] == ""
            assert candidates[0]["sector"] == ""


class TestDiscoveryCooldown:
    def test_respects_cooldown(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)

            result1 = disc.maybe_run(held_symbols=set())
            assert result1 is not None

            result2 = disc.maybe_run(held_symbols=set())
            assert result2 is None

    def test_runs_after_cooldown_expires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=1, max_candidates=10)

            result1 = disc.maybe_run(held_symbols=set())
            assert result1 is not None

            time.sleep(1.1)

            result2 = disc.maybe_run(held_symbols=set())
            assert result2 is not None

    def test_disabled_when_no_trending_file(self):
        api = _mock_api()
        disc = Discovery(api, trending_file="", min_change=1.0, interval=900, max_candidates=10)
        result = disc.maybe_run(held_symbols=set())
        assert result is None

    def test_returns_none_when_file_missing(self):
        api = _mock_api()
        disc = Discovery(api, trending_file="/nonexistent/file.json", min_change=1.0, interval=900, max_candidates=10)
        result = disc.maybe_run(held_symbols=set())
        assert result is None
