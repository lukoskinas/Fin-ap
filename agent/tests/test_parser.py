import pytest
from agent.parser import parse_trades, parse_response, TradeProposal


class TestParseTrades:
    def test_parses_wrapped_object(self):
        """Most common format: {"trades": [...]}"""
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}
        valid_symbols = {"AAPL", "MSFT"}
        result = parse_trades(data, valid_symbols)
        assert len(result) == 1
        assert result[0] == TradeProposal(side="BUY", symbol="AAPL", quantity=5.0)

    def test_parses_bare_array(self):
        """Fallback: bare JSON array."""
        data = [{"side": "SELL", "symbol": "MSFT", "quantity": 3}]
        result = parse_trades(data, {"AAPL", "MSFT"})
        assert len(result) == 1
        assert result[0].side == "SELL"

    def test_parses_single_key_wrapper(self):
        """Any single-key object wrapping a list."""
        data = {"decisions": [{"side": "BUY", "symbol": "AAPL", "quantity": 2}]}
        result = parse_trades(data, {"AAPL"})
        assert len(result) == 1

    def test_empty_trades(self):
        data = {"trades": []}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_unknown_symbol(self):
        data = {"trades": [{"side": "BUY", "symbol": "ZZZZ", "quantity": 5}]}
        result = parse_trades(data, {"AAPL", "MSFT"})
        assert result == []

    def test_rejects_invalid_side(self):
        data = {"trades": [{"side": "HOLD", "symbol": "AAPL", "quantity": 5}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_missing_fields(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL"}]}  # no quantity or amount
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_excessive_quantity(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 99999}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_zero_quantity(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 0}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_negative_quantity(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": -5}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_keeps_valid_drops_invalid(self):
        """Mixed valid and invalid trades — keeps valid ones."""
        data = {"trades": [
            {"side": "BUY", "symbol": "AAPL", "quantity": 5},
            {"side": "BUY", "symbol": "ZZZZ", "quantity": 5},
            {"side": "SELL", "symbol": "MSFT", "quantity": 3},
        ]}
        result = parse_trades(data, {"AAPL", "MSFT"})
        assert len(result) == 2
        assert result[0].symbol == "AAPL"
        assert result[1].symbol == "MSFT"

    def test_preserves_float_quantity(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5.0}]}
        result = parse_trades(data, {"AAPL"})
        assert len(result) == 1
        assert result[0].quantity == 5.0

    def test_handles_non_list_non_dict(self):
        """If Ollama returns a string or number, return empty."""
        result = parse_trades("just a string", {"AAPL"})
        assert result == []


class TestParseTradesWithAmount:
    def test_parses_amount_based_trade(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "amount": 500}]}
        result = parse_trades(data, {"AAPL"})
        assert len(result) == 1
        assert result[0].side == "BUY"
        assert result[0].symbol == "AAPL"
        assert result[0].quantity is None
        assert result[0].amount == 500.0

    def test_parses_fractional_quantity(self):
        data = {"trades": [{"side": "SELL", "symbol": "AAPL", "quantity": 2.5}]}
        result = parse_trades(data, {"AAPL"})
        assert len(result) == 1
        assert result[0].quantity == 2.5
        assert result[0].amount is None

    def test_rejects_both_quantity_and_amount(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5, "amount": 500}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_neither_quantity_nor_amount(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL"}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_zero_amount(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "amount": 0}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_rejects_negative_amount(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "amount": -100}]}
        result = parse_trades(data, {"AAPL"})
        assert result == []

    def test_mixed_quantity_and_amount_trades(self):
        data = {"trades": [
            {"side": "BUY", "symbol": "AAPL", "amount": 500},
            {"side": "SELL", "symbol": "MSFT", "quantity": 2.5},
        ]}
        result = parse_trades(data, {"AAPL", "MSFT"})
        assert len(result) == 2
        assert result[0].amount == 500.0
        assert result[1].quantity == 2.5


class TestExtractReasoning:
    def test_extracts_reasoning_string(self):
        data = {
            "reasoning": "NVDA looks strong",
            "trades": [{"side": "BUY", "symbol": "NVDA", "amount": 500}],
        }
        reasoning, proposals = parse_response(data, {"NVDA"})
        assert reasoning == "NVDA looks strong"
        assert len(proposals) == 1

    def test_missing_reasoning_returns_empty(self):
        data = {"trades": [{"side": "BUY", "symbol": "NVDA", "amount": 500}]}
        reasoning, proposals = parse_response(data, {"NVDA"})
        assert reasoning == ""
        assert len(proposals) == 1

    def test_non_string_reasoning_returns_empty(self):
        data = {"reasoning": 123, "trades": []}
        reasoning, proposals = parse_response(data, {"NVDA"})
        assert reasoning == ""
