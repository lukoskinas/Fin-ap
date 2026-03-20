from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.trader import Trader


def _mock_config():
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
        "balance": 50000.0, "portfolio_value": 10000.0,
        "total_pnl": 1000.0, "total_pnl_percent": 5.0,
    }
    api.get_portfolio.return_value = {
        "holdings": [
            {"symbol": "AAPL", "quantity": 20, "avg_cost_basis": 175.0,
             "current_price": 182.5, "market_value": 3650.0,
             "unrealized_pnl": 150.0, "unrealized_pnl_percent": 4.3},
        ],
        "total_value": 3650.0,
    }
    api.get_quote.side_effect = lambda symbol: {
        "MSFT": {"price": 416.4, "percent_change": 0.5},
        "GOOGL": {"price": 141.8, "percent_change": 1.2},
    }.get(symbol)
    api.get_recent_trades.return_value = []
    api.place_trade.return_value = {
        "id": "trade-1", "symbol": "MSFT", "side": "BUY",
        "quantity": 10, "price_per_share": 416.4, "total_cost": 4164.0,
    }
    return api


class TestIntegration:
    def test_full_tick_buy_and_sell(self):
        """Complete tick: LLM proposes a buy and a sell, both execute."""
        api = _mock_api()
        api.place_trade.side_effect = [
            {"id": "t1", "symbol": "MSFT", "side": "BUY", "quantity": 10,
             "price_per_share": 416.4, "total_cost": 4164.0},
            {"id": "t2", "symbol": "AAPL", "side": "SELL", "quantity": 5,
             "price_per_share": 182.5, "total_cost": 912.5},
        ]

        llm = MagicMock()
        llm.chat.return_value = {"trades": [
            {"side": "BUY", "symbol": "MSFT", "quantity": 10},
            {"side": "SELL", "symbol": "AAPL", "quantity": 5},
        ]}

        trader = Trader(api, llm, _mock_config())
        result = trader.tick()

        assert result["proposed"] == 2
        assert result["executed"] == 2
        assert result["failed"] == 0

    def test_tick_with_no_trades(self):
        """LLM decides to hold — no trades placed."""
        api = _mock_api()
        llm = MagicMock()
        llm.chat.return_value = {"trades": []}

        trader = Trader(api, llm, _mock_config())
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_tick_handles_llm_failure(self):
        """If LLM fails, tick is skipped gracefully."""
        api = _mock_api()
        llm = MagicMock()
        from agent.ollama_client import OllamaError
        llm.chat.side_effect = OllamaError("timeout")

        trader = Trader(api, llm, _mock_config())
        result = trader.tick()

        assert result.get("skipped") is True
        api.place_trade.assert_not_called()

    def test_tick_handles_malformed_llm_response(self):
        """If LLM returns garbage, no trades execute."""
        api = _mock_api()
        llm = MagicMock()
        llm.chat.return_value = "this is not json structure"

        trader = Trader(api, llm, _mock_config())
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()
