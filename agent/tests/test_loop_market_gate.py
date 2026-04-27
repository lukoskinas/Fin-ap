from unittest.mock import MagicMock, patch
import pytest

from agent.loop import _remaining_opportunities, run_loop
from agent.api_client import ApiError


class TestRemainingOpportunities:
    def test_computes_correctly(self):
        from datetime import datetime, timezone, timedelta
        next_close = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        result = _remaining_opportunities(next_close, llm_cooldown=1800)  # 30 min
        assert result == 4  # 2h / 30min = 4

    def test_returns_zero_when_past_close(self):
        from datetime import datetime, timezone, timedelta
        next_close = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        result = _remaining_opportunities(next_close, llm_cooldown=1800)
        assert result == 0

    def test_returns_none_when_next_close_is_none(self):
        result = _remaining_opportunities(None, llm_cooldown=1800)
        assert result is None


class TestRunLoopMarketGate:
    def _make_trader(self, market_open=True, next_close_offset_hours=2):
        from datetime import datetime, timezone, timedelta

        trader = MagicMock()
        trader.poll.return_value = None
        trader.think.return_value = {"proposed": 0, "executed": 0, "failed": 0}

        next_close = (datetime.now(timezone.utc) + timedelta(hours=next_close_offset_hours)).isoformat()
        market_status = {
            "is_open": market_open,
            "status": "OPEN" if market_open else "CLOSED",
            "next_open": "2026-04-29T09:30:00+00:00",
            "next_close": next_close,
        }
        trader._api.get_market_status.return_value = market_status
        return trader

    def test_think_called_when_market_open(self):
        trader = self._make_trader(market_open=True)

        # Run one iteration by making sleep raise after first call
        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1, ran_first_think=False)

        trader.think.assert_called_once()

    def test_think_skipped_when_market_closed(self):
        trader = self._make_trader(market_open=False)

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1, ran_first_think=False)

        trader.think.assert_not_called()

    def test_think_called_when_status_check_fails(self):
        """Fail-open: ApiError on status check must not block think()."""
        trader = self._make_trader(market_open=True)
        trader._api.get_market_status.side_effect = ApiError("connection refused")

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1, ran_first_think=False)

        trader.think.assert_called_once()

    def test_remaining_opportunities_passed_to_think(self):
        trader = self._make_trader(market_open=True, next_close_offset_hours=1)
        # 1h / 30min cooldown = 2 opportunities

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1800, ran_first_think=False)

        call_kwargs = trader.think.call_args
        assert call_kwargs.kwargs.get("remaining_opportunities") == 2

    def test_think_not_double_fired_when_market_open_at_startup(self):
        """When __main__ ran think() (ran_first_think=True), the loop must wait a full cooldown."""
        trader = self._make_trader(market_open=True)

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                # llm_cooldown is very large so it won't expire in the test
                run_loop(trader, tick_interval=1, llm_cooldown=999999, ran_first_think=True)

        # think() should NOT be called because cooldown hasn't expired
        trader.think.assert_not_called()
