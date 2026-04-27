from agent.prompt_builder import build_system_prompt, build_user_prompt


STRATEGY_TEXT = "You are a momentum trader. Buy stocks going up."

SAMPLE_SUMMARY = {
    "balance": 10450.0,
    "total_pnl_percent": 2.3,
    "portfolio_value": 5000.0,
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

SAMPLE_DISCOVERY = [
    {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5,
     "name": "Tesla Inc", "sector": "Consumer Cyclical"},
]

DEFAULT_STRATEGY = "balanced"


class TestBuildSystemPrompt:
    def test_contains_strategy(self):
        prompt = build_system_prompt(STRATEGY_TEXT)
        assert "momentum trader" in prompt

    def test_contains_json_format_rules(self):
        prompt = build_system_prompt(STRATEGY_TEXT)
        assert "JSON" in prompt
        assert '"trades"' in prompt
        assert '"reasoning"' in prompt

    def test_contains_amount_and_quantity_instructions(self):
        prompt = build_system_prompt(STRATEGY_TEXT)
        assert "amount" in prompt
        assert "quantity" in prompt

    def test_uses_default_when_strategy_empty(self):
        prompt = build_system_prompt("")
        assert len(prompt) > 100  # still has format rules and default persona

    def test_contains_position_limit_constraint(self):
        prompt = build_system_prompt(STRATEGY_TEXT, max_positions=10)
        assert "10 positions" in prompt
        assert "sell" in prompt.lower()


class TestBuildUserPrompt:
    def test_contains_account_info(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "$10,450.00" in prompt
        assert "2.3%" in prompt

    def test_contains_holdings(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "AAPL" in prompt
        assert "MSFT" in prompt
        assert "$178.20" in prompt

    def test_contains_watchlist_quotes(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "GOOGL" in prompt
        assert "NVDA" in prompt

    def test_contains_recent_trades(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "BUY" in prompt and "AAPL" in prompt
        assert "SELL" in prompt and "MSFT" in prompt

    def test_includes_discovery_section(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
                                   discovery=SAMPLE_DISCOVERY)
        assert "DISCOVERY" in prompt or "Discovery" in prompt
        assert "TSLA" in prompt
        assert "Tesla Inc" in prompt
        assert "3.5%" in prompt

    def test_no_discovery_section_when_none(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
                                   discovery=None)
        assert "TSLA" not in prompt

    def test_empty_holdings(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, [], SAMPLE_QUOTES, SAMPLE_TRADES)
        assert "No current holdings" in prompt

    def test_empty_trades(self):
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, [])
        assert "No recent trades" in prompt

    def test_shows_position_count_under_limit(self):
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
            max_positions=10
        )
        assert "2/10" in prompt  # SAMPLE_HOLDINGS has 2 entries

    def test_shows_over_limit_warning(self):
        many_holdings = [
            {"symbol": f"S{i}", "quantity": 1, "avg_cost_basis": 100.0,
             "current_price": 110.0, "unrealized_pnl": 10.0, "unrealized_pnl_percent": 10.0}
            for i in range(12)
        ]
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, many_holdings, SAMPLE_QUOTES, SAMPLE_TRADES,
            max_positions=10
        )
        assert "12/10" in prompt
        assert "OVER LIMIT" in prompt

    def test_shows_over_limit_warning_at_limit(self):
        at_limit_holdings = [
            {"symbol": f"S{i}", "quantity": 1, "avg_cost_basis": 100.0,
             "current_price": 110.0, "unrealized_pnl": 10.0, "unrealized_pnl_percent": 10.0}
            for i in range(10)
        ]
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, at_limit_holdings, SAMPLE_QUOTES, SAMPLE_TRADES,
            max_positions=10
        )
        assert "10/10" in prompt
        assert "OVER LIMIT" in prompt


class TestBuildUserPromptMarketContext:
    def test_shows_market_open_with_opportunities(self):
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
            market_status="OPEN", remaining_opportunities=4,
        )
        assert "MARKET: OPEN" in prompt
        assert "4 trading opportunities" in prompt

    def test_shows_last_opportunity(self):
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
            market_status="OPEN", remaining_opportunities=1,
        )
        assert "Last trading opportunity today" in prompt

    def test_shows_market_closed(self):
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
            market_status="CLOSED", remaining_opportunities=None,
        )
        assert "MARKET: CLOSED" in prompt

    def test_no_market_section_when_defaults(self):
        # Default call (no market args) should not break existing behaviour
        prompt = build_user_prompt(SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES)
        # Market section is omitted when market_status is None
        assert "MARKET:" not in prompt

    def test_shows_no_more_opportunities_when_zero(self):
        prompt = build_user_prompt(
            SAMPLE_SUMMARY, SAMPLE_HOLDINGS, SAMPLE_QUOTES, SAMPLE_TRADES,
            market_status="OPEN", remaining_opportunities=0,
        )
        assert "No more trading opportunities today" in prompt
        assert "~0" not in prompt
