import json
from unittest.mock import patch, MagicMock
import pytest

from agent.api_client import ApiClient, ApiError


ACCOUNT_ID = "550e8400-e29b-41d4-a716-446655440000"
BASE_URL = "http://localhost:8000/api"


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.text = json.dumps(json_data or {})
    resp.headers = {"content-type": "application/json"}
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        resp.raise_for_status.side_effect = Exception(f"HTTP {status_code}")
    return resp


class TestGetAccountSummary:
    def test_returns_summary(self):
        summary = {
            "id": ACCOUNT_ID, "name": "Bot", "balance": 10000.0,
            "portfolio_value": 5000.0, "total_pnl": 500.0, "total_pnl_percent": 3.3,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, summary)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_account_summary()
            assert result["balance"] == 10000.0
            assert result["total_pnl_percent"] == 3.3
            mock.assert_called_once_with(f"{BASE_URL}/accounts/{ACCOUNT_ID}/summary", timeout=10)

    def test_raises_on_error(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError):
                client.get_account_summary()


class TestGetPortfolio:
    def test_returns_holdings(self):
        portfolio = {
            "holdings": [
                {"symbol": "AAPL", "quantity": 10, "avg_cost_basis": 178.2,
                 "current_price": 182.5, "market_value": 1825.0,
                 "unrealized_pnl": 43.0, "unrealized_pnl_percent": 2.4},
            ],
            "total_value": 1825.0,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, portfolio)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_portfolio()
            assert len(result["holdings"]) == 1
            assert result["holdings"][0]["symbol"] == "AAPL"


class TestGetQuote:
    def test_returns_quote(self):
        quote = {"symbol": "AAPL", "price": 182.5, "change": 1.5, "percent_change": 0.83,
                 "high": 184.0, "low": 180.0, "open": 181.0, "previous_close": 181.0, "timestamp": 1700000000}
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, quote)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_quote("AAPL")
            assert result["price"] == 182.5

    def test_returns_none_on_404(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_quote("ZZZZ")
            assert result is None


class TestGetRecentTrades:
    def test_returns_trades(self):
        trades_resp = {
            "trades": [
                {"id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
                 "side": "BUY", "quantity": 10, "price_per_share": 182.5,
                 "total_cost": 1825.0, "created_at": "2026-03-19T10:00:00Z"},
            ],
            "total": 1,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, trades_resp)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_recent_trades(limit=10)
            assert len(result) == 1
            assert result[0]["side"] == "BUY"


class TestPlaceTrade:
    def test_places_trade(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
            "side": "BUY", "quantity": 5, "price_per_share": 182.5,
            "total_cost": 912.5, "created_at": "2026-03-19T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "AAPL", quantity=5)
            assert result["price_per_share"] == 182.5
            call_kwargs = mock.call_args
            body = call_kwargs[1]["json"]
            assert body["account_id"] == ACCOUNT_ID
            assert body["side"] == "BUY"
            assert body["symbol"] == "AAPL"
            assert body["quantity"] == 5

    def test_raises_on_failure(self):
        with patch("agent.api_client.requests.post", return_value=_mock_response(400, {"detail": "Insufficient balance"})):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError, match="Insufficient balance"):
                client.place_trade("BUY", "AAPL", quantity=9999)


class TestGetProfile:
    def test_returns_profile(self):
        profile = {"symbol": "AAPL", "name": "Apple Inc", "sector": "Technology",
                   "logo": "https://example.com/logo.png", "currency": "USD", "exchange": "NASDAQ"}
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, profile)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_profile("AAPL")
            assert result["name"] == "Apple Inc"
            assert result["sector"] == "Technology"

    def test_returns_none_on_404(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_profile("ZZZZ")
            assert result is None


class TestPlaceTradeWithAmount:
    def test_places_trade_with_quantity(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
            "side": "BUY", "quantity": 2.5, "price_per_share": 182.5,
            "total_cost": 456.25, "created_at": "2026-04-14T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "AAPL", quantity=2.5)
            body = mock.call_args[1]["json"]
            assert body["quantity"] == 2.5
            assert "amount" not in body

    def test_places_trade_with_amount(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "NVDA",
            "side": "BUY", "quantity": 3.5, "price_per_share": 142.85,
            "total_cost": 500.0, "created_at": "2026-04-14T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "NVDA", amount=500.0)
            body = mock.call_args[1]["json"]
            assert body["amount"] == 500.0
            assert "quantity" not in body


class TestGetMarketStatus:
    def test_returns_open_status(self):
        status = {
            "is_open": True,
            "status": "OPEN",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-28T16:00:00-04:00",
        }
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(200, status)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_market_status()

        assert result["is_open"] is True
        assert result["status"] == "OPEN"
        assert "next_close" in result
        mock.assert_called_once_with(f"{BASE_URL}/market/status", timeout=10)

    def test_returns_closed_status(self):
        status = {
            "is_open": False,
            "status": "CLOSED",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-29T16:00:00-04:00",
        }
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(200, status)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_market_status()

        assert result["is_open"] is False

    def test_raises_api_error_on_failure(self):
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(503)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError):
                client.get_market_status()
