from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery
from agent.trader import Trader


def _mock_config():
    cfg = MagicMock()
    cfg.recent_trades_limit = 10
    cfg.max_trade_value = None
    cfg.max_trades_per_day = None
    cfg.max_position_percent = None
    cfg.min_cash_reserve_percent = None
    cfg.trade_cooldown_seconds = None
    cfg.trades_log_file = "/dev/null"
    cfg.max_positions = 10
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


def _mock_discovery(candidates=None):
    disc = MagicMock(spec=Discovery)
    disc.maybe_run.return_value = candidates
    return disc


class TestIntegration:
    def test_full_poll_think_buy_and_sell(self):
        """Complete cycle: poll, then think with a buy and a sell."""
        api = _mock_api()
        api.place_trade.side_effect = [
            {"id": "t1", "symbol": "MSFT", "side": "BUY", "quantity": 10,
             "price_per_share": 416.4, "total_cost": 4164.0},
            {"id": "t2", "symbol": "AAPL", "side": "SELL", "quantity": 5,
             "price_per_share": 182.5, "total_cost": 912.5},
        ]

        llm = MagicMock()
        llm.chat.return_value = {
            "reasoning": "MSFT looks strong, taking AAPL profits",
            "trades": [
                {"side": "BUY", "symbol": "MSFT", "amount": 4164.0},
                {"side": "SELL", "symbol": "AAPL", "quantity": 5.0},
            ],
        }

        trader = Trader(api, llm, _mock_config(),
                        strategy_text="test strategy",
                        discovery=_mock_discovery([
                            {"symbol": "MSFT", "price": 416.4, "percent_change": 0.5,
                             "name": "Microsoft", "sector": "Technology"},
                        ]))
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 2
        assert result["executed"] == 2
        assert result["failed"] == 0

    def test_poll_think_with_no_trades(self):
        api = _mock_api()
        llm = MagicMock()
        llm.chat.return_value = {"reasoning": "Holding steady", "trades": []}

        trader = Trader(api, llm, _mock_config(),
                        strategy_text="test", discovery=_mock_discovery())
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_poll_think_handles_llm_failure(self):
        api = _mock_api()
        from agent.ollama_client import OllamaError
        llm = MagicMock()
        llm.chat.side_effect = OllamaError("timeout")

        trader = Trader(api, llm, _mock_config(),
                        strategy_text="test", discovery=_mock_discovery())
        trader.poll()
        result = trader.think()

        assert result.get("skipped") is True
        api.place_trade.assert_not_called()

    def test_discovery_candidates_become_tradeable(self):
        """Discovery finds TSLA, LLM buys it."""
        api = _mock_api()
        api.place_trade.return_value = {
            "id": "t1", "symbol": "TSLA", "side": "BUY",
            "quantity": 2.0, "price_per_share": 250.0, "total_cost": 500.0,
        }

        llm = MagicMock()
        llm.chat.return_value = {
            "reasoning": "TSLA momentum play",
            "trades": [{"side": "BUY", "symbol": "TSLA", "amount": 500}],
        }

        discovery_candidates = [
            {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5,
             "name": "Tesla", "sector": "Auto"},
        ]

        trader = Trader(api, llm, _mock_config(),
                        strategy_text="test",
                        discovery=_mock_discovery(discovery_candidates))
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 1
        assert result["executed"] == 1
