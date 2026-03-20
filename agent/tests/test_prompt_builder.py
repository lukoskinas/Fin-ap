from agent.prompt_builder import build_trading_prompt


SAMPLE_SUMMARY = {
    "balance": 10450.0,
    "total_pnl_percent": 2.3,
}

SAMPLE_HOLDINGS = [
    {"symbol": "AAPL", "quantity": 10, "avg_cost_basis": 178.2,
     "current_price": 182.5, "unrealized_pnl": 43.0, "unrealized_pnl_percent": 2.4},
    {"symbol": "MSFT", "quantity": 5, "avg_cost_basis": 410.0,
     "current_price": 416.4, "unrealized_pnl": 32.0, "unrealized_pnl_percent": 1.6},
]

SAMPLE_QUOTES = {
    "GOOGL": {"price": 141.8, "percent_change": 1.2},
    "NVDA": {"price": 875.3, "percent_change": -0.8},
}

SAMPLE_TRADES = [
    {"symbol": "AAPL", "side": "BUY", "quantity": 5, "price_per_share": 182.5,
     "created_at": "2026-03-19T10:00:00Z"},
    {"symbol": "MSFT", "side": "SELL", "quantity": 2, "price_per_share": 415.0,
     "created_at": "2026-03-18T14:00:00Z"},
]


class TestBuildTradingPrompt:
    def test_contains_account_info(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "$10,450.00" in prompt
        assert "2.3%" in prompt

    def test_contains_holdings(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "AAPL" in prompt
        assert "10 shares" in prompt
        assert "$178.20" in prompt
        assert "MSFT" in prompt

    def test_contains_watchlist_quotes(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "GOOGL" in prompt
        assert "$141.80" in prompt
        assert "NVDA" in prompt

    def test_contains_recent_trades(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "BUY AAPL" in prompt
        assert "SELL MSFT" in prompt

    def test_contains_json_format_instructions(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert '"side"' in prompt
        assert '"symbol"' in prompt
        assert '"quantity"' in prompt
        assert "JSON" in prompt

    def test_empty_holdings(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, [], SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "No current holdings" in prompt

    def test_empty_trades(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, [])
        assert "No recent trades" in prompt

    def test_empty_watchlist(self):
        prompt = build_trading_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, {}, SAMPLE_TRADES)
        # Should still work, just no watchlist section
        assert "ACCOUNT" in prompt
