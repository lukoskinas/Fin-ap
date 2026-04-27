import os
import pytest
from unittest.mock import patch

from agent.config import load_config


def _env(**overrides):
    """Return a minimal valid env dict with optional overrides."""
    base = {
        "API_BASE_URL": "http://localhost:8000/api",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "ACCOUNT_ID": "550e8400-e29b-41d4-a716-446655440000",
        "OLLAMA_MODEL": "mistral-nemo:latest",
        "OLLAMA_TEMPERATURE": "0.3",
        "OLLAMA_TIMEOUT": "120",
        "TICK_INTERVAL": "120",
        "WATCHLIST": "AAPL,MSFT,GOOGL",
        "RECENT_TRADES_LIMIT": "10",
        "LOG_LEVEL": "INFO",
    }
    base.update(overrides)
    return base


# Note: "missing" tests explicitly set the key to "" to override any system env.

class TestConfig:
    def test_loads_valid_config(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.api_base_url == "http://localhost:8000/api"
            assert cfg.account_id == "550e8400-e29b-41d4-a716-446655440000"
            assert cfg.ollama_model == "mistral-nemo:latest"
            assert cfg.ollama_temperature == 0.3
            assert cfg.tick_interval == 120
            assert cfg.watchlist == ["AAPL", "MSFT", "GOOGL"]
            assert cfg.recent_trades_limit == 10

    def test_missing_account_id_raises(self):
        env = _env(ACCOUNT_ID="")
        with patch.dict(os.environ, env, clear=False):
            with pytest.raises(ValueError, match="ACCOUNT_ID"):
                load_config()

    def test_missing_watchlist_raises(self):
        env = _env(WATCHLIST="")
        with patch.dict(os.environ, env, clear=False):
            with pytest.raises(ValueError, match="WATCHLIST"):
                load_config()

    def test_optional_guardrails_default_none(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.max_trade_value is None
            assert cfg.max_trades_per_day is None
            assert cfg.max_position_percent is None
            assert cfg.min_cash_reserve_percent is None
            assert cfg.trade_cooldown_seconds is None

    def test_guardrails_parsed_when_set(self):
        env = _env(
            MAX_TRADE_VALUE="500.0",
            MAX_TRADES_PER_DAY="10",
            MAX_POSITION_PERCENT="30.0",
            MIN_CASH_RESERVE_PERCENT="20.0",
            TRADE_COOLDOWN_SECONDS="3600",
        )
        with patch.dict(os.environ, env, clear=False):
            cfg = load_config()
            assert cfg.max_trade_value == 500.0
            assert cfg.max_trades_per_day == 10
            assert cfg.max_position_percent == 30.0
            assert cfg.min_cash_reserve_percent == 20.0
            assert cfg.trade_cooldown_seconds == 3600

    def test_new_defaults(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.strategy_file == "strategy.md"
            assert cfg.llm_cooldown == 900
            assert cfg.discovery_trending_file == "/data/wsb_trending.json"
            assert cfg.discovery_max_candidates == 10
            assert cfg.discovery_interval == 900
            assert cfg.discovery_min_change == 1.0
            assert cfg.trades_log_file == "trades_agent.log"

    def test_new_fields_parsed_when_set(self):
        env = _env(
            STRATEGY_FILE="my_strategy.md",
            LLM_COOLDOWN="600",
            DISCOVERY_TRENDING_FILE="/tmp/trending.json",
            DISCOVERY_MAX_CANDIDATES="5",
            DISCOVERY_INTERVAL="1800",
            DISCOVERY_MIN_CHANGE="2.5",
            TRADES_LOG_FILE="my_trades.log",
        )
        with patch.dict(os.environ, env, clear=False):
            cfg = load_config()
            assert cfg.strategy_file == "my_strategy.md"
            assert cfg.llm_cooldown == 600
            assert cfg.discovery_trending_file == "/tmp/trending.json"
            assert cfg.discovery_max_candidates == 5
            assert cfg.discovery_interval == 1800
            assert cfg.discovery_min_change == 2.5
            assert cfg.trades_log_file == "my_trades.log"

    def test_discovery_trending_file_defaults(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.discovery_trending_file == "/data/wsb_trending.json"
            assert cfg.discovery_max_candidates == 10

    def test_tick_interval_default_changed(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.tick_interval == 120

    def test_max_positions_defaults_to_10(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.max_positions == 10

    def test_max_positions_reads_from_env(self):
        with patch.dict(os.environ, _env(MAX_POSITIONS="5"), clear=False):
            cfg = load_config()
            assert cfg.max_positions == 5
