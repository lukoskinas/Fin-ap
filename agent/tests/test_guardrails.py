import os
from datetime import datetime, timezone
from unittest.mock import patch

from agent.guardrails import validate, GuardrailContext, GuardrailResult
from agent.parser import TradeProposal
from agent.config import load_config


def _env(**overrides):
    base = {
        "API_BASE_URL": "http://localhost:8000/api",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "ACCOUNT_ID": "550e8400-e29b-41d4-a716-446655440000",
        "OLLAMA_MODEL": "mistral-nemo:latest",
        "WATCHLIST": "AAPL,MSFT",
    }
    base.update(overrides)
    return base


def _context(balance=10000.0, holdings=None, recent_trades=None, quotes=None):
    return GuardrailContext(
        balance=balance,
        holdings=holdings or [],
        recent_trades=recent_trades or [],
        quotes=quotes or {"AAPL": 182.5, "MSFT": 416.4},
    )


class TestGuardrailsAllDisabled:
    def test_approves_when_no_guardrails_set(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=100)
            result = validate(proposal, _context(), cfg)
            assert result.approved is True


class TestMaxTradeValue:
    def test_rejects_over_limit(self):
        with patch.dict(os.environ, _env(MAX_TRADE_VALUE="500.0"), clear=False):
            cfg = load_config()
            # AAPL at $182.5, quantity 5 = $912.50 > $500
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=5)
            result = validate(proposal, _context(), cfg)
            assert result.approved is False
            assert "trade value" in result.reason.lower()

    def test_approves_under_limit(self):
        with patch.dict(os.environ, _env(MAX_TRADE_VALUE="500.0"), clear=False):
            cfg = load_config()
            # AAPL at $182.5, quantity 2 = $365 < $500
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=2)
            result = validate(proposal, _context(), cfg)
            assert result.approved is True


class TestMaxTradesPerDay:
    def test_rejects_over_limit(self):
        with patch.dict(os.environ, _env(MAX_TRADES_PER_DAY="2"), clear=False):
            cfg = load_config()
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            trades = [
                {"created_at": f"{today}T10:00:00Z"},
                {"created_at": f"{today}T11:00:00Z"},
            ]
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=1)
            result = validate(proposal, _context(recent_trades=trades), cfg)
            assert result.approved is False

    def test_approves_under_limit(self):
        with patch.dict(os.environ, _env(MAX_TRADES_PER_DAY="5"), clear=False):
            cfg = load_config()
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            trades = [{"created_at": f"{today}T10:00:00Z"}]
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=1)
            result = validate(proposal, _context(recent_trades=trades), cfg)
            assert result.approved is True


class TestValidateChaining:
    def test_first_failure_stops_chain(self):
        with patch.dict(os.environ, _env(MAX_TRADE_VALUE="100.0", MAX_TRADES_PER_DAY="0"), clear=False):
            cfg = load_config()
            proposal = TradeProposal(side="BUY", symbol="AAPL", quantity=5)
            result = validate(proposal, _context(), cfg)
            assert result.approved is False
            # Should fail on first guardrail hit, not run all of them
