import os
from unittest.mock import MagicMock, patch
import pytest

from agent.trader import Trader


def _mock_config():
    """Return a config with no guardrails enabled."""
    cfg = MagicMock()
    cfg.watchlist = ["AAPL", "MSFT", "GOOGL"]
    cfg.recent_trades_limit = 10
    cfg.max_trade_value = None
    cfg.max_trades_per_day = None
    cfg.max_position_percent = None
    cfg.min_cash_reserve_percent = None
    cfg.trade_cooldown_seconds = None
    return cfg


def _mock_api():
    api = MagicMock()
    api.get_account_summary.return_value = {
        "balance": 10000.0, "portfolio_value": 5000.0,
        "total_pnl": 500.0, "total_pnl_percent": 3.3,
    }
    api.get_portfolio.return_value = {
        "holdings": [
            {"symbol": "AAPL", "quantity": 10, "avg_cost_basis": 178.2,
             "current_price": 182.5, "market_value": 1825.0,
             "unrealized_pnl": 43.0, "unrealized_pnl_percent": 2.4},
        ],
        "total_value": 1825.0,
    }
    api.get_quote.return_value = {"price": 141.8, "percent_change": 1.2}
    api.get_recent_trades.return_value = [
        {"symbol": "AAPL", "side": "BUY", "quantity": 10,
         "price_per_share": 182.5, "created_at": "2026-03-19T10:00:00Z"},
    ]
    api.place_trade.return_value = {
        "id": "abc", "symbol": "AAPL", "side": "BUY", "quantity": 5,
        "price_per_share": 182.5, "total_cost": 912.5,
    }
    return api


def _mock_llm(response_data):
    llm = MagicMock()
    llm.chat.return_value = response_data
    return llm


class TestTraderTick:
    def test_full_tick_executes_trade(self):
        api = _mock_api()
        llm = _mock_llm({"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 1
        assert result["executed"] == 1
        api.place_trade.assert_called_once_with("BUY", "AAPL", 5)

    def test_empty_trades_no_execution(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_invalid_symbol_filtered_out(self):
        api = _mock_api()
        llm = _mock_llm({"trades": [{"side": "BUY", "symbol": "ZZZZ", "quantity": 5}]})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_trade_api_failure_continues(self):
        """If one trade fails at the API level, others still execute."""
        api = _mock_api()
        from agent.api_client import ApiError
        api.place_trade.side_effect = [
            ApiError("Insufficient balance"),
            {"id": "def", "symbol": "MSFT", "side": "SELL", "quantity": 3,
             "price_per_share": 416.4, "total_cost": 1249.2},
        ]
        llm = _mock_llm({"trades": [
            {"side": "BUY", "symbol": "AAPL", "quantity": 999},
            {"side": "SELL", "symbol": "MSFT", "quantity": 3},
        ]})
        cfg = _mock_config()
        # MSFT must be in holdings for valid_symbols
        api.get_portfolio.return_value["holdings"].append(
            {"symbol": "MSFT", "quantity": 5, "avg_cost_basis": 410.0,
             "current_price": 416.4, "market_value": 2082.0,
             "unrealized_pnl": 32.0, "unrealized_pnl_percent": 1.6}
        )

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 2
        assert result["executed"] == 1
        assert result["failed"] == 1

    def test_fetches_quotes_for_watchlist_symbols(self):
        """Symbols in watchlist but not in holdings should get quotes fetched."""
        api = _mock_api()
        # AAPL is in holdings, MSFT and GOOGL are watchlist-only
        api.get_quote.return_value = {"price": 416.4, "percent_change": 0.5}
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        cfg.watchlist = ["AAPL", "MSFT", "GOOGL"]

        trader = Trader(api, llm, cfg)
        trader.tick()

        # Should fetch quotes for MSFT and GOOGL (AAPL is already in holdings)
        quote_calls = [call[0][0] for call in api.get_quote.call_args_list]
        assert "MSFT" in quote_calls
        assert "GOOGL" in quote_calls
