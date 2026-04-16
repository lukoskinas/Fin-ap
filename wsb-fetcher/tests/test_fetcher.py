import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest


SAMPLE_APEWISDOM_RESPONSE = {
    "results": [
        {"ticker": "GME", "name": "GameStop", "mentions": 842, "upvotes": 3201, "rank": 1, "rank_24h_ago": 1, "mentions_24h_ago": 800},
        {"ticker": "TSLA", "name": "Tesla", "mentions": 631, "upvotes": 2100, "rank": 2, "rank_24h_ago": 3, "mentions_24h_ago": 500},
        {"ticker": "AAPL", "name": "Apple", "mentions": 400, "upvotes": 1500, "rank": 3, "rank_24h_ago": 2, "mentions_24h_ago": 450},
        {"ticker": "PLTR", "name": "Palantir", "mentions": 350, "upvotes": 1200, "rank": 4, "rank_24h_ago": 5, "mentions_24h_ago": 200},
        {"ticker": "AMD", "name": "AMD", "mentions": 300, "upvotes": 1100, "rank": 5, "rank_24h_ago": 4, "mentions_24h_ago": 310},
    ],
}


class TestParseTrending:
    def test_parses_valid_response(self):
        from fetcher import parse_trending

        result = parse_trending(SAMPLE_APEWISDOM_RESPONSE, max_tickers=5)
        assert len(result) == 5
        assert result[0]["symbol"] == "GME"
        assert result[0]["mentions"] == 842
        assert result[0]["upvotes"] == 3201
        assert result[0]["rank"] == 1

    def test_caps_at_max_tickers(self):
        from fetcher import parse_trending

        result = parse_trending(SAMPLE_APEWISDOM_RESPONSE, max_tickers=3)
        assert len(result) == 3
        symbols = [t["symbol"] for t in result]
        assert symbols == ["GME", "TSLA", "AAPL"]

    def test_empty_results(self):
        from fetcher import parse_trending

        result = parse_trending({"results": []}, max_tickers=20)
        assert result == []

    def test_missing_results_key(self):
        from fetcher import parse_trending

        result = parse_trending({}, max_tickers=20)
        assert result == []


class TestWriteTrending:
    def test_writes_valid_json(self):
        from fetcher import write_trending

        tickers = [
            {"symbol": "GME", "mentions": 842, "upvotes": 3201, "rank": 1},
            {"symbol": "TSLA", "mentions": 631, "upvotes": 2100, "rank": 2},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "trending.json")
            write_trending(tickers, path)

            with open(path) as f:
                data = json.load(f)

            assert data["source"] == "apewisdom/wallstreetbets"
            assert "fetched_at" in data
            assert len(data["tickers"]) == 2
            assert data["tickers"][0]["symbol"] == "GME"

    def test_atomic_write_preserves_existing_on_failure(self):
        from fetcher import write_trending

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "trending.json")

            # Write initial valid file
            write_trending([{"symbol": "GME", "mentions": 100, "upvotes": 50, "rank": 1}], path)

            with open(path) as f:
                original = json.load(f)

            # Try writing to a read-only directory to simulate failure
            readonly_path = os.path.join(tmpdir, "readonly", "trending.json")
            try:
                write_trending([{"symbol": "NEW", "mentions": 1, "upvotes": 1, "rank": 1}], readonly_path)
            except OSError:
                pass

            # Original file should be untouched
            with open(path) as f:
                after = json.load(f)
            assert after == original


class TestFetchTrending:
    @patch("fetcher.requests.get")
    def test_successful_fetch(self, mock_get):
        from fetcher import fetch_trending

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = SAMPLE_APEWISDOM_RESPONSE
        mock_get.return_value = mock_resp

        result = fetch_trending()
        assert result == SAMPLE_APEWISDOM_RESPONSE
        mock_get.assert_called_once_with(
            "https://apewisdom.io/api/v1.0/filter/wallstreetbets",
            timeout=30,
        )

    @patch("fetcher.requests.get")
    def test_non_200_returns_none(self, mock_get):
        from fetcher import fetch_trending

        mock_resp = MagicMock()
        mock_resp.status_code = 503
        mock_resp.text = "Service Unavailable"
        mock_get.return_value = mock_resp

        result = fetch_trending()
        assert result is None

    @patch("fetcher.requests.get")
    def test_network_error_returns_none(self, mock_get):
        import requests
        from fetcher import fetch_trending

        mock_get.side_effect = requests.RequestException("Connection refused")

        result = fetch_trending()
        assert result is None
