import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    # Connection
    api_base_url: str
    ollama_base_url: str
    account_id: str

    # LLM
    ollama_model: str
    ollama_temperature: float
    ollama_timeout: int

    # Agent behavior
    tick_interval: int
    watchlist: list[str]
    recent_trades_limit: int
    log_level: str

    # Guardrails (all optional)
    max_trade_value: float | None
    max_trades_per_day: int | None
    max_position_percent: float | None
    min_cash_reserve_percent: float | None
    trade_cooldown_seconds: int | None

    # New: strategy
    strategy_file: str

    # New: LLM cooldown
    llm_cooldown: int

    # New: discovery
    discovery_trending_file: str
    discovery_max_candidates: int
    discovery_interval: int
    discovery_min_change: float

    # New: tick logging
    trades_log_file: str

    # Position limit
    max_positions: int


def _require(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise ValueError(f"Required environment variable {name} is not set")
    return val


def _optional_float(name: str) -> float | None:
    val = os.environ.get(name, "").strip()
    return float(val) if val else None


def _optional_int(name: str) -> int | None:
    val = os.environ.get(name, "").strip()
    return int(val) if val else None


def load_config() -> Config:
    load_dotenv()

    return Config(
        api_base_url=_require("API_BASE_URL"),
        ollama_base_url=_require("OLLAMA_BASE_URL"),
        account_id=_require("ACCOUNT_ID"),
        ollama_model=os.environ.get("OLLAMA_MODEL", "mistral-nemo:latest"),
        ollama_temperature=float(os.environ.get("OLLAMA_TEMPERATURE", "0.3")),
        ollama_timeout=int(os.environ.get("OLLAMA_TIMEOUT", "120")),
        tick_interval=int(os.environ.get("TICK_INTERVAL", "120")),
        watchlist=[s.strip() for s in _require("WATCHLIST").split(",") if s.strip()],
        recent_trades_limit=int(os.environ.get("RECENT_TRADES_LIMIT", "10")),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        max_trade_value=_optional_float("MAX_TRADE_VALUE"),
        max_trades_per_day=_optional_int("MAX_TRADES_PER_DAY"),
        max_position_percent=_optional_float("MAX_POSITION_PERCENT"),
        min_cash_reserve_percent=_optional_float("MIN_CASH_RESERVE_PERCENT"),
        trade_cooldown_seconds=_optional_int("TRADE_COOLDOWN_SECONDS"),
        strategy_file=os.environ.get("STRATEGY_FILE", "strategy.md"),
        llm_cooldown=int(os.environ.get("LLM_COOLDOWN", "900")),
        discovery_trending_file=os.environ.get("DISCOVERY_TRENDING_FILE", "/data/wsb_trending.json"),
        discovery_max_candidates=int(os.environ.get("DISCOVERY_MAX_CANDIDATES", "10")),
        discovery_interval=int(os.environ.get("DISCOVERY_INTERVAL", "900")),
        discovery_min_change=float(os.environ.get("DISCOVERY_MIN_CHANGE", "1.0")),
        trades_log_file=os.environ.get("TRADES_LOG_FILE", "trades_agent.log"),
        max_positions=int(os.environ.get("MAX_POSITIONS", "10")),
    )
