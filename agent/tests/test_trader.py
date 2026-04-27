from unittest.mock import MagicMock, patch
import pytest

from agent.trader import Trader
from agent.api_client import ApiError


def _mock_config():
    cfg = MagicMock()
    cfg.watchlist = ["AAPL", "MSFT", "GOOGL"]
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


class TestPoll:
    def test_poll_fetches_data(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()

        api.get_account_summary.assert_called_once()
        api.get_portfolio.assert_called_once()
        api.get_recent_trades.assert_called_once_with(limit=10)

    def test_poll_fetches_watchlist_quotes(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()

        # AAPL in holdings, MSFT and GOOGL should have quotes fetched
        quote_calls = [call[0][0] for call in api.get_quote.call_args_list]
        assert "MSFT" in quote_calls
        assert "GOOGL" in quote_calls

    def test_poll_runs_discovery(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = [
            {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5, "name": "Tesla", "sector": "Auto"}
        ]

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()

        discovery.maybe_run.assert_called_once()
        assert trader._discovery_candidates is not None
        assert len(trader._discovery_candidates) == 1


class TestThink:
    def test_think_calls_llm_and_executes(self):
        api = _mock_api()
        llm = _mock_llm({
            "reasoning": "AAPL looks good",
            "trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}],
        })
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 1
        assert result["executed"] == 1
        llm.chat.assert_called_once()

    def test_think_executes_amount_based_trade(self):
        api = _mock_api()
        llm = _mock_llm({
            "reasoning": "Buying $500 of AAPL",
            "trades": [{"side": "BUY", "symbol": "AAPL", "amount": 500}],
        })
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 1
        assert result["executed"] == 1
        api.place_trade.assert_called_once_with("BUY", "AAPL", amount=500.0)

    def test_think_executes_quantity_based_trade(self):
        api = _mock_api()
        llm = _mock_llm({
            "trades": [{"side": "SELL", "symbol": "AAPL", "quantity": 2.5}],
        })
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        result = trader.think()

        assert result["executed"] == 1
        api.place_trade.assert_called_once_with("SELL", "AAPL", quantity=2.5)

    def test_think_with_no_prior_poll_raises(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        discovery = MagicMock()

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        with pytest.raises(RuntimeError, match="poll"):
            trader.think()

    def test_think_includes_discovery_symbols_as_valid(self):
        """Discovery candidates should be valid trade targets."""
        api = _mock_api()
        llm = _mock_llm({
            "trades": [{"side": "BUY", "symbol": "TSLA", "amount": 500}],
        })
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = [
            {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5, "name": "Tesla", "sector": "Auto"}
        ]

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        result = trader.think()

        assert result["proposed"] == 1
        assert result["executed"] == 1

    def test_think_handles_llm_failure(self):
        api = _mock_api()
        from agent.ollama_client import OllamaError
        llm = MagicMock()
        llm.chat.side_effect = OllamaError("timeout")
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        result = trader.think()

        assert result.get("skipped") is True

    def test_think_passes_market_context_to_prompt(self):
        api = _mock_api()
        llm = _mock_llm({"trades": [], "reasoning": "holding"})
        cfg = _mock_config()
        discovery = MagicMock()
        discovery.maybe_run.return_value = None

        with patch("agent.trader.build_user_prompt") as mock_build:
            mock_build.return_value = "MARKET: OPEN | ~3 trading opportunities remaining today\n..."
            trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
            trader.poll()
            trader.think(remaining_opportunities=3)

        _, kwargs = mock_build.call_args
        assert kwargs.get("remaining_opportunities") == 3
        assert kwargs.get("market_status") == "OPEN"
