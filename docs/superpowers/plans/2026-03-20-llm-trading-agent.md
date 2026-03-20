# LLM Trading Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an autonomous LLM trading agent that uses local Ollama to place trades on the Fin-ap paper trading app via its HTTP API.

**Architecture:** Standalone Python project in `agent/` that runs a timer loop — each tick fetches portfolio state from the backend API, builds a compact prompt, sends it to Ollama, parses the JSON trade response, validates against pluggable guardrails, and executes trades via the API.

**Tech Stack:** Python 3.12+, `requests` for HTTP, `ollama` SDK (>=0.4) for LLM, `python-dotenv` for config, `pytest` for tests.

**Spec:** `docs/superpowers/specs/2026-03-19-llm-trading-agent-design.md`

---

### Task 1: Project Scaffolding

**Files:**
- Create: `agent/requirements.txt`
- Create: `agent/.env.example`
- Create: `agent/.gitignore`
- Create: `agent/agent/__init__.py`
- Create: `agent/agent/__main__.py` (placeholder)
- Create: `agent/tests/__init__.py`
- Create: `agent/CLAUDE.md`

- [ ] **Step 1: Create directory structure**

```bash
mkdir -p agent/agent agent/tests
```

- [ ] **Step 2: Create `agent/requirements.txt`**

```
requests>=2.31
ollama>=0.4
python-dotenv>=1.0
pytest>=8.0
```

- [ ] **Step 3: Create `agent/.env.example`**

```env
# Connection
API_BASE_URL=http://localhost:8000/api
OLLAMA_BASE_URL=http://localhost:11434
ACCOUNT_ID=

# LLM
OLLAMA_MODEL=mistral-nemo:latest
OLLAMA_TEMPERATURE=0.3
OLLAMA_TIMEOUT=120

# Agent Behavior
TICK_INTERVAL=300
WATCHLIST=AAPL,MSFT,GOOGL,NVDA,AMZN
RECENT_TRADES_LIMIT=10
LOG_LEVEL=INFO

# Guardrails (all optional, empty = disabled)
MAX_TRADE_VALUE=
MAX_TRADES_PER_DAY=
MAX_POSITION_PERCENT=
MIN_CASH_RESERVE_PERCENT=
TRADE_COOLDOWN_SECONDS=
```

- [ ] **Step 4: Create `agent/.gitignore`**

```
.env
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 5: Create `agent/agent/__init__.py`**

Empty file.

- [ ] **Step 6: Create `agent/agent/__main__.py`** (placeholder)

```python
def main():
    print("Agent starting... (not yet implemented)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 7: Create `agent/tests/__init__.py`**

Empty file.

- [ ] **Step 8: Create `agent/CLAUDE.md`**

```markdown
# CLAUDE.md — LLM Trading Agent

## Overview

Autonomous trading agent that uses local Ollama LLMs to trade on Fin-ap.
Interacts with the backend exclusively via HTTP API — just another client.

## Commands

```bash
cd agent
pip install -r requirements.txt        # Install dependencies
python -m agent                        # Run the agent
pytest -v                              # Run all tests
pytest -v tests/test_config.py         # Run single test file
```

## Architecture

- `config.py` — loads .env, validates required values
- `api_client.py` — typed HTTP wrapper around backend API
- `ollama_client.py` — Ollama SDK wrapper
- `prompt_builder.py` — assembles LLM prompt from market state
- `guardrails.py` — pluggable trade validation chain
- `trader.py` — tick orchestrator: fetch → prompt → LLM → validate → execute
- `loop.py` — timer loop with error handling

## Key Design Decisions

- Single-turn prompts only — no conversation history between ticks
- LLM output uses `side` field (not `action`) to match backend's TradeCreate schema
- Agent injects `account_id` from config — LLM doesn't need to know it
- Guardrails all disabled by default — setting a config value activates a check
- `format="json"` used with Ollama; parser handles both bare arrays and wrapped objects
```

- [ ] **Step 9: Install dependencies and verify**

Run: `cd agent && pip install -r requirements.txt`
Expected: All packages install successfully.

- [ ] **Step 10: Verify entry point works**

Run: `cd agent && python -m agent`
Expected: Prints "Agent starting... (not yet implemented)"

- [ ] **Step 11: Commit**

```bash
git add agent/
git commit -m "feat(agent): scaffold project structure with config template and CLAUDE.md"
```

---

### Task 2: Config Module

**Files:**
- Create: `agent/agent/config.py`
- Create: `agent/tests/test_config.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_config.py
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
        "TICK_INTERVAL": "300",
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
            assert cfg.tick_interval == 300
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.config'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/config.py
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
        tick_interval=int(os.environ.get("TICK_INTERVAL", "300")),
        watchlist=[s.strip() for s in _require("WATCHLIST").split(",") if s.strip()],
        recent_trades_limit=int(os.environ.get("RECENT_TRADES_LIMIT", "10")),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        max_trade_value=_optional_float("MAX_TRADE_VALUE"),
        max_trades_per_day=_optional_int("MAX_TRADES_PER_DAY"),
        max_position_percent=_optional_float("MAX_POSITION_PERCENT"),
        min_cash_reserve_percent=_optional_float("MIN_CASH_RESERVE_PERCENT"),
        trade_cooldown_seconds=_optional_int("TRADE_COOLDOWN_SECONDS"),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_config.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/config.py agent/tests/test_config.py
git commit -m "feat(agent): add config module with env loading and validation"
```

---

### Task 3: API Client

**Files:**
- Create: `agent/agent/api_client.py`
- Create: `agent/tests/test_api_client.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_api_client.py
import json
from unittest.mock import patch, MagicMock
import pytest

from agent.api_client import ApiClient, ApiError


ACCOUNT_ID = "550e8400-e29b-41d4-a716-446655440000"
BASE_URL = "http://localhost:8000/api"


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.text = json.dumps(json_data or {})
    resp.headers = {"content-type": "application/json"}
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        resp.raise_for_status.side_effect = Exception(f"HTTP {status_code}")
    return resp


class TestGetAccountSummary:
    def test_returns_summary(self):
        summary = {
            "id": ACCOUNT_ID, "name": "Bot", "balance": 10000.0,
            "portfolio_value": 5000.0, "total_pnl": 500.0, "total_pnl_percent": 3.3,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, summary)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_account_summary()
            assert result["balance"] == 10000.0
            assert result["total_pnl_percent"] == 3.3
            mock.assert_called_once_with(f"{BASE_URL}/accounts/{ACCOUNT_ID}/summary", timeout=10)

    def test_raises_on_error(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError):
                client.get_account_summary()


class TestGetPortfolio:
    def test_returns_holdings(self):
        portfolio = {
            "holdings": [
                {"symbol": "AAPL", "quantity": 10, "avg_cost_basis": 178.2,
                 "current_price": 182.5, "market_value": 1825.0,
                 "unrealized_pnl": 43.0, "unrealized_pnl_percent": 2.4},
            ],
            "total_value": 1825.0,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, portfolio)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_portfolio()
            assert len(result["holdings"]) == 1
            assert result["holdings"][0]["symbol"] == "AAPL"


class TestGetQuote:
    def test_returns_quote(self):
        quote = {"symbol": "AAPL", "price": 182.5, "change": 1.5, "percent_change": 0.83,
                 "high": 184.0, "low": 180.0, "open": 181.0, "previous_close": 181.0, "timestamp": 1700000000}
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, quote)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_quote("AAPL")
            assert result["price"] == 182.5

    def test_returns_none_on_404(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_quote("ZZZZ")
            assert result is None


class TestGetRecentTrades:
    def test_returns_trades(self):
        trades_resp = {
            "trades": [
                {"id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
                 "side": "BUY", "quantity": 10, "price_per_share": 182.5,
                 "total_cost": 1825.0, "created_at": "2026-03-19T10:00:00Z"},
            ],
            "total": 1,
        }
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, trades_resp)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_recent_trades(limit=10)
            assert len(result) == 1
            assert result[0]["side"] == "BUY"


class TestPlaceTrade:
    def test_places_trade(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
            "side": "BUY", "quantity": 5, "price_per_share": 182.5,
            "total_cost": 912.5, "created_at": "2026-03-19T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "AAPL", 5)
            assert result["price_per_share"] == 182.5
            call_kwargs = mock.call_args
            body = call_kwargs[1]["json"]
            assert body["account_id"] == ACCOUNT_ID
            assert body["side"] == "BUY"
            assert body["symbol"] == "AAPL"
            assert body["quantity"] == 5

    def test_raises_on_failure(self):
        with patch("agent.api_client.requests.post", return_value=_mock_response(400, {"detail": "Insufficient balance"})):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError, match="Insufficient balance"):
                client.place_trade("BUY", "AAPL", 9999)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_api_client.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.api_client'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/api_client.py
import logging
import requests

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Raised when an API call fails."""
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ApiClient:
    def __init__(self, base_url: str, account_id: str, timeout: int = 10):
        self._base_url = base_url.rstrip("/")
        self._account_id = account_id
        self._timeout = timeout

    def get_account_summary(self) -> dict:
        resp = requests.get(
            f"{self._base_url}/accounts/{self._account_id}/summary",
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get account summary: {resp.text}", resp.status_code)
        return resp.json()

    def get_portfolio(self) -> dict:
        resp = requests.get(
            f"{self._base_url}/portfolio",
            params={"account_id": self._account_id},
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get portfolio: {resp.text}", resp.status_code)
        return resp.json()

    def get_quote(self, symbol: str) -> dict | None:
        resp = requests.get(
            f"{self._base_url}/stocks/{symbol}/quote",
            timeout=self._timeout,
        )
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            raise ApiError(f"Failed to get quote for {symbol}: {resp.text}", resp.status_code)
        return resp.json()

    def get_recent_trades(self, limit: int = 10) -> list[dict]:
        resp = requests.get(
            f"{self._base_url}/trades",
            params={"account_id": self._account_id, "limit": limit},
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get trades: {resp.text}", resp.status_code)
        return resp.json()["trades"]

    def place_trade(self, side: str, symbol: str, quantity: int) -> dict:
        resp = requests.post(
            f"{self._base_url}/trades",
            json={
                "account_id": self._account_id,
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
            },
            timeout=self._timeout,
        )
        if resp.status_code not in (200, 201):
            detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            raise ApiError(f"Trade failed: {detail}", resp.status_code)
        return resp.json()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_api_client.py -v`
Expected: All 7 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/api_client.py agent/tests/test_api_client.py
git commit -m "feat(agent): add API client with typed wrappers for all backend endpoints"
```

---

### Task 4: Ollama Client

**Files:**
- Create: `agent/agent/ollama_client.py`
- Create: `agent/tests/test_ollama_client.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_ollama_client.py
from unittest.mock import patch, MagicMock
import pytest

from agent.ollama_client import OllamaClient, OllamaError


class TestChat:
    def test_returns_parsed_json(self):
        mock_response = {"message": {"content": '{"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            result = client.chat("test prompt")
            assert result == {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}

    def test_returns_raw_on_invalid_json(self):
        mock_response = {"message": {"content": "not valid json"}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            with pytest.raises(OllamaError, match="Invalid JSON"):
                client.chat("test prompt")

    def test_raises_on_ollama_error(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.side_effect = Exception("connection refused")
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            with pytest.raises(OllamaError, match="connection refused"):
                client.chat("test prompt")

    def test_passes_correct_params(self):
        mock_response = {"message": {"content": '{"trades": []}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_chat = MockClient.return_value.chat
            mock_chat.return_value = mock_response
            client = OllamaClient(model="llama3.1:8b", base_url="http://myhost:11434", temperature=0.5, timeout=60)
            client.chat("my prompt")
            MockClient.assert_called_once_with(host="http://myhost:11434", timeout=60)
            mock_chat.assert_called_once_with(
                model="llama3.1:8b",
                messages=[{"role": "user", "content": "my prompt"}],
                format="json",
                options={"temperature": 0.5, "num_ctx": 8192},
            )


class TestVerifyConnection:
    def test_succeeds_with_exact_match(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "mistral-nemo:latest"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:latest")
            assert client.verify_connection() is True

    def test_succeeds_with_base_name_match(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "mistral-nemo:latest"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:7b")
            assert client.verify_connection() is True

    def test_raises_when_model_not_found(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "llama3.1:8b"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:latest")
            with pytest.raises(OllamaError, match="not found"):
                client.verify_connection()

    def test_raises_on_connection_failure(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.list.side_effect = Exception("connection refused")
            client = OllamaClient(model="mistral-nemo:latest")
            with pytest.raises(OllamaError, match="Cannot connect"):
                client.verify_connection()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_ollama_client.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.ollama_client'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/ollama_client.py
import json
import logging
import time

import ollama

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Raised when an Ollama call fails."""
    pass


class OllamaClient:
    def __init__(self, model: str, base_url: str = "http://localhost:11434",
                 temperature: float = 0.3, timeout: int = 120):
        self._model = model
        self._temperature = temperature
        self._client = ollama.Client(host=base_url, timeout=timeout)

    def chat(self, prompt: str) -> dict:
        start = time.time()
        try:
            response = self._client.chat(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                format="json",
                options={"temperature": self._temperature, "num_ctx": 8192},
            )
        except Exception as e:
            raise OllamaError(f"Ollama call failed: {e}") from e

        elapsed = time.time() - start
        raw = response["message"]["content"]
        logger.info("[ollama] Response received in %.1fs", elapsed)
        logger.debug("[ollama] Raw response: %s", raw)

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            logger.error("[ollama] Invalid JSON response: %s", raw)
            raise OllamaError(f"Invalid JSON from Ollama: {e}") from e

        return parsed

    def verify_connection(self) -> bool:
        try:
            models = self._client.list()
            available = [m.model for m in models.models]
            if self._model not in available:
                # Try matching without tag
                base_model = self._model.split(":")[0]
                if not any(base_model in m for m in available):
                    raise OllamaError(
                        f"Model '{self._model}' not found. Available: {available}"
                    )
            return True
        except OllamaError:
            raise
        except Exception as e:
            raise OllamaError(f"Cannot connect to Ollama: {e}") from e
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_ollama_client.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/ollama_client.py agent/tests/test_ollama_client.py
git commit -m "feat(agent): add Ollama client with JSON parsing and connection verification"
```

---

### Task 5: Response Parser

**Files:**
- Create: `agent/agent/parser.py`
- Create: `agent/tests/test_parser.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_parser.py
import pytest
from agent.parser import parse_trades, TradeProposal


class TestParseTrades:
    def test_parses_wrapped_object(self):
        """Most common format: {"trades": [...]}"""
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}
        valid_symbols = {"AAPL", "MSFT"}
        result = parse_trades(data, valid_symbols)
        assert len(result) == 1
        assert result[0] == TradeProposal(side="BUY", symbol="AAPL", quantity=5)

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
        data = {"trades": [{"side": "BUY", "symbol": "AAPL"}]}  # no quantity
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

    def test_coerces_float_quantity_to_int(self):
        data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5.0}]}
        result = parse_trades(data, {"AAPL"})
        assert len(result) == 1
        assert result[0].quantity == 5

    def test_handles_non_list_non_dict(self):
        """If Ollama returns a string or number, return empty."""
        result = parse_trades("just a string", {"AAPL"})
        assert result == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_parser.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.parser'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/parser.py
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MAX_QUANTITY = 10_000
VALID_SIDES = {"BUY", "SELL"}


@dataclass(frozen=True)
class TradeProposal:
    side: str
    symbol: str
    quantity: int


def _extract_trade_list(data) -> list | None:
    """Extract a list of trade dicts from various JSON shapes."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        # {"trades": [...]} or any single-key wrapper
        if len(data) == 1:
            val = next(iter(data.values()))
            if isinstance(val, list):
                return val
        # Try "trades" key specifically even if there are other keys
        if "trades" in data and isinstance(data["trades"], list):
            return data["trades"]
    return None


def parse_trades(data, valid_symbols: set[str]) -> list[TradeProposal]:
    trade_list = _extract_trade_list(data)
    if trade_list is None:
        logger.warning("[parse] Could not extract trade list from response: %s", type(data).__name__)
        return []

    proposals = []
    for i, item in enumerate(trade_list):
        if not isinstance(item, dict):
            logger.warning("[parse] Trade %d is not a dict: %s", i, type(item).__name__)
            continue

        side = item.get("side")
        symbol = item.get("symbol")
        quantity_raw = item.get("quantity")

        # Validate side
        if side not in VALID_SIDES:
            logger.warning("[parse] Trade %d rejected: invalid side '%s'", i, side)
            continue

        # Validate symbol
        if not isinstance(symbol, str) or symbol not in valid_symbols:
            logger.warning("[parse] Trade %d rejected: unknown symbol '%s'", i, symbol)
            continue

        # Validate quantity
        if quantity_raw is None:
            logger.warning("[parse] Trade %d rejected: missing quantity", i)
            continue
        try:
            quantity = int(quantity_raw)
        except (TypeError, ValueError):
            logger.warning("[parse] Trade %d rejected: invalid quantity '%s'", i, quantity_raw)
            continue
        if quantity <= 0 or quantity > MAX_QUANTITY:
            logger.warning("[parse] Trade %d rejected: quantity %d out of range (1-%d)", i, quantity, MAX_QUANTITY)
            continue

        proposals.append(TradeProposal(side=side, symbol=symbol, quantity=quantity))

    return proposals
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_parser.py -v`
Expected: All 13 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/parser.py agent/tests/test_parser.py
git commit -m "feat(agent): add response parser with flexible unwrapping and sanity validation"
```

---

### Task 6: Prompt Builder

**Files:**
- Create: `agent/agent/prompt_builder.py`
- Create: `agent/tests/test_prompt_builder.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_prompt_builder.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_prompt_builder.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.prompt_builder'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/prompt_builder.py
import logging

logger = logging.getLogger(__name__)


def _format_currency(value: float) -> str:
    return f"${value:,.2f}"


def _format_percent(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_trading_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
) -> str:
    lines = [
        "You are a stock trading agent. Analyze the market data and decide trades.",
        "",
        f"ACCOUNT: {_format_currency(summary['balance'])} cash | Total P&L: {_format_percent(summary['total_pnl_percent'])}",
        "",
    ]

    # Holdings
    lines.append("HOLDINGS:")
    if holdings:
        for h in holdings:
            lines.append(
                f"  {h['symbol']}: {h['quantity']} shares @ avg {_format_currency(h['avg_cost_basis'])} "
                f"| now {_format_currency(h['current_price'])} "
                f"| P&L: {_format_currency(h['unrealized_pnl'])} ({_format_percent(h['unrealized_pnl_percent'])})"
            )
    else:
        lines.append("  No current holdings.")
    lines.append("")

    # Watchlist quotes
    if watchlist_quotes:
        lines.append("WATCHLIST QUOTES:")
        for symbol, q in watchlist_quotes.items():
            lines.append(f"  {symbol}: {_format_currency(q['price'])} ({_format_percent(q['percent_change'])})")
        lines.append("")

    # Recent trades
    lines.append("RECENT TRADES:")
    if recent_trades:
        for t in recent_trades:
            date = t["created_at"][:10] if isinstance(t["created_at"], str) else str(t["created_at"])[:10]
            lines.append(
                f"  {date} {t['side']} {t['symbol']} x{t['quantity']} @ {_format_currency(t['price_per_share'])}"
            )
    else:
        lines.append("  No recent trades.")
    lines.append("")

    # Rules
    lines.extend([
        "RULES:",
        '- Respond ONLY with valid JSON',
        '- Format: {"trades": [{"side": "BUY"|"SELL", "symbol": "...", "quantity": N}, ...]}',
        '- Use an empty array if no trades: {"trades": []}',
        '- Only trade symbols listed above. Only trade if you have conviction.',
        '',
        'Respond with JSON only, no explanation.',
    ])

    prompt = "\n".join(lines)
    estimated_tokens = len(prompt) // 4  # rough estimate
    logger.info("[prompt] Prompt built: ~%d tokens (estimated)", estimated_tokens)
    logger.debug("[prompt] Full prompt:\n%s", prompt)
    return prompt
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_prompt_builder.py -v`
Expected: All 8 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/prompt_builder.py agent/tests/test_prompt_builder.py
git commit -m "feat(agent): add prompt builder with compact market state formatting"
```

---

### Task 7: Guardrails

**Files:**
- Create: `agent/agent/guardrails.py`
- Create: `agent/tests/test_guardrails.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_guardrails.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_guardrails.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.guardrails'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/guardrails.py
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from agent.parser import TradeProposal

logger = logging.getLogger(__name__)


@dataclass
class GuardrailResult:
    approved: bool
    reason: str | None = None


@dataclass
class GuardrailContext:
    balance: float
    holdings: list[dict]
    recent_trades: list[dict]
    quotes: dict[str, float]


def _check_max_trade_value(proposal, context, max_value):
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    trade_value = price * proposal.quantity
    if trade_value > max_value:
        return GuardrailResult(
            approved=False,
            reason=f"Trade value ${trade_value:,.2f} exceeds max ${max_value:,.2f}",
        )
    return GuardrailResult(approved=True)


def _check_max_trades_per_day(proposal, context, max_trades):
    now = datetime.now(timezone.utc)
    today_trades = 0
    for t in context.recent_trades:
        created = t.get("created_at", "")
        if isinstance(created, str) and created[:10] == now.strftime("%Y-%m-%d"):
            today_trades += 1
    if today_trades >= max_trades:
        return GuardrailResult(
            approved=False,
            reason=f"Already {today_trades} trades today, max is {max_trades}",
        )
    return GuardrailResult(approved=True)


def _check_max_position_percent(proposal, context, max_percent):
    if proposal.side == "SELL":
        return GuardrailResult(approved=True)
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    # Current position value
    current_qty = 0
    for h in context.holdings:
        if h["symbol"] == proposal.symbol:
            current_qty = h["quantity"]
            break
    new_qty = current_qty + proposal.quantity
    position_value = new_qty * price
    total_portfolio = context.balance + sum(
        h["quantity"] * context.quotes.get(h["symbol"], 0) for h in context.holdings
    )
    if total_portfolio <= 0:
        return GuardrailResult(approved=True)
    position_pct = (position_value / total_portfolio) * 100
    if position_pct > max_percent:
        return GuardrailResult(
            approved=False,
            reason=f"Position {proposal.symbol} would be {position_pct:.1f}% of portfolio, max is {max_percent:.1f}%",
        )
    return GuardrailResult(approved=True)


def _check_min_cash_reserve(proposal, context, min_percent):
    if proposal.side == "SELL":
        return GuardrailResult(approved=True)
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    trade_cost = price * proposal.quantity
    remaining_cash = context.balance - trade_cost
    total_portfolio = context.balance + sum(
        h["quantity"] * context.quotes.get(h["symbol"], 0) for h in context.holdings
    )
    if total_portfolio <= 0:
        return GuardrailResult(approved=True)
    cash_pct = (remaining_cash / total_portfolio) * 100
    if cash_pct < min_percent:
        return GuardrailResult(
            approved=False,
            reason=f"Cash would drop to {cash_pct:.1f}% of portfolio, min is {min_percent:.1f}%",
        )
    return GuardrailResult(approved=True)


def _check_cooldown(proposal, context, cooldown_seconds):
    now = datetime.now(timezone.utc)
    for t in context.recent_trades:
        if t.get("symbol") != proposal.symbol:
            continue
        created = t.get("created_at", "")
        if isinstance(created, str):
            try:
                trade_time = datetime.fromisoformat(created.replace("Z", "+00:00"))
                elapsed = (now - trade_time).total_seconds()
                if elapsed < cooldown_seconds:
                    return GuardrailResult(
                        approved=False,
                        reason=f"Cooldown: last {proposal.symbol} trade was {elapsed:.0f}s ago, min is {cooldown_seconds}s",
                    )
            except ValueError:
                continue
    return GuardrailResult(approved=True)


def validate(proposal: TradeProposal, context: GuardrailContext, config) -> GuardrailResult:
    checks = []

    if config.max_trade_value is not None:
        checks.append(("max_trade_value", lambda p, c: _check_max_trade_value(p, c, config.max_trade_value)))
    if config.max_trades_per_day is not None:
        checks.append(("max_trades_per_day", lambda p, c: _check_max_trades_per_day(p, c, config.max_trades_per_day)))
    if config.max_position_percent is not None:
        checks.append(("max_position_percent", lambda p, c: _check_max_position_percent(p, c, config.max_position_percent)))
    if config.min_cash_reserve_percent is not None:
        checks.append(("min_cash_reserve", lambda p, c: _check_min_cash_reserve(p, c, config.min_cash_reserve_percent)))
    if config.trade_cooldown_seconds is not None:
        checks.append(("cooldown", lambda p, c: _check_cooldown(p, c, config.trade_cooldown_seconds)))

    for name, check in checks:
        try:
            result = check(proposal, context)
            if not result.approved:
                logger.info("[guardrails] %s %s x%d -> REJECTED (%s): %s",
                            proposal.side, proposal.symbol, proposal.quantity, name, result.reason)
                return result
        except Exception as e:
            logger.error("[guardrails] Check '%s' raised exception: %s", name, e)
            return GuardrailResult(approved=False, reason=f"Guardrail '{name}' error: {e}")

    return GuardrailResult(approved=True)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_guardrails.py -v`
Expected: All 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/guardrails.py agent/tests/test_guardrails.py
git commit -m "feat(agent): add pluggable guardrails framework with all checks disabled by default"
```

---

### Task 8: Trader Orchestrator

**Files:**
- Create: `agent/agent/trader.py`
- Create: `agent/tests/test_trader.py`

- [ ] **Step 1: Write the failing tests**

```python
# agent/tests/test_trader.py
import os
from unittest.mock import MagicMock, patch
import pytest

from agent.trader import Trader


def _mock_config():
    """Return a config with no guardrails enabled."""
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


class TestTraderTick:
    def test_full_tick_executes_trade(self):
        api = _mock_api()
        llm = _mock_llm({"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 1
        assert result["executed"] == 1
        api.place_trade.assert_called_once_with("BUY", "AAPL", 5)

    def test_empty_trades_no_execution(self):
        api = _mock_api()
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_invalid_symbol_filtered_out(self):
        api = _mock_api()
        llm = _mock_llm({"trades": [{"side": "BUY", "symbol": "ZZZZ", "quantity": 5}]})
        cfg = _mock_config()

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 0
        assert result["executed"] == 0
        api.place_trade.assert_not_called()

    def test_trade_api_failure_continues(self):
        """If one trade fails at the API level, others still execute."""
        api = _mock_api()
        from agent.api_client import ApiError
        api.place_trade.side_effect = [
            ApiError("Insufficient balance"),
            {"id": "def", "symbol": "MSFT", "side": "SELL", "quantity": 3,
             "price_per_share": 416.4, "total_cost": 1249.2},
        ]
        llm = _mock_llm({"trades": [
            {"side": "BUY", "symbol": "AAPL", "quantity": 999},
            {"side": "SELL", "symbol": "MSFT", "quantity": 3},
        ]})
        cfg = _mock_config()
        # MSFT must be in holdings for valid_symbols
        api.get_portfolio.return_value["holdings"].append(
            {"symbol": "MSFT", "quantity": 5, "avg_cost_basis": 410.0,
             "current_price": 416.4, "market_value": 2082.0,
             "unrealized_pnl": 32.0, "unrealized_pnl_percent": 1.6}
        )

        trader = Trader(api, llm, cfg)
        result = trader.tick()

        assert result["proposed"] == 2
        assert result["executed"] == 1
        assert result["failed"] == 1

    def test_fetches_quotes_for_watchlist_symbols(self):
        """Symbols in watchlist but not in holdings should get quotes fetched."""
        api = _mock_api()
        # AAPL is in holdings, MSFT and GOOGL are watchlist-only
        api.get_quote.return_value = {"price": 416.4, "percent_change": 0.5}
        llm = _mock_llm({"trades": []})
        cfg = _mock_config()
        cfg.watchlist = ["AAPL", "MSFT", "GOOGL"]

        trader = Trader(api, llm, cfg)
        trader.tick()

        # Should fetch quotes for MSFT and GOOGL (AAPL is already in holdings)
        quote_calls = [call[0][0] for call in api.get_quote.call_args_list]
        assert "MSFT" in quote_calls
        assert "GOOGL" in quote_calls
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd agent && python -m pytest tests/test_trader.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.trader'`

- [ ] **Step 3: Write the implementation**

```python
# agent/agent/trader.py
import logging

from agent.api_client import ApiClient, ApiError
from agent.guardrails import GuardrailContext, validate
from agent.ollama_client import OllamaClient, OllamaError
from agent.parser import parse_trades
from agent.prompt_builder import build_trading_prompt

logger = logging.getLogger(__name__)


class Trader:
    def __init__(self, api: ApiClient, llm: OllamaClient, config):
        self._api = api
        self._llm = llm
        self._config = config

    def tick(self) -> dict:
        # 1. Fetch state
        summary = self._api.get_account_summary()
        portfolio = self._api.get_portfolio()
        holdings = portfolio["holdings"]
        recent_trades = self._api.get_recent_trades(limit=self._config.recent_trades_limit)

        held_symbols = {h["symbol"] for h in holdings}
        logger.info("[fetch] Portfolio: %s cash, %d holdings, P&L %+.1f%%",
                     f"${summary['balance']:,.2f}", len(holdings), summary["total_pnl_percent"])

        # 2. Fetch watchlist quotes (skip symbols already in holdings)
        watchlist_quotes = {}
        quotes_map = {}

        # Add held symbols' prices to quotes map
        for h in holdings:
            quotes_map[h["symbol"]] = h["current_price"]

        # Fetch quotes for watchlist symbols not in holdings
        for symbol in self._config.watchlist:
            if symbol in held_symbols:
                continue
            try:
                quote = self._api.get_quote(symbol)
                if quote:
                    watchlist_quotes[symbol] = {
                        "price": quote["price"],
                        "percent_change": quote.get("percent_change", 0),
                    }
                    quotes_map[symbol] = quote["price"]
            except ApiError as e:
                logger.warning("[fetch] Failed to get quote for %s: %s", symbol, e)

        logger.info("[fetch] Quotes: %s",
                     " ".join(f"{s}=${p:.2f}" for s, p in quotes_map.items()))

        # 3. Build prompt
        prompt = build_trading_prompt(summary, holdings, watchlist_quotes, recent_trades)

        # 4. Call LLM
        try:
            response_data = self._llm.chat(prompt)
        except OllamaError as e:
            logger.error("[ollama] LLM call failed: %s", e)
            return {"proposed": 0, "executed": 0, "failed": 0, "skipped": True}

        # 5. Parse response
        valid_symbols = held_symbols | set(self._config.watchlist)
        proposals = parse_trades(response_data, valid_symbols)
        logger.info("[parse] Parsed %d trade proposals", len(proposals))

        # 6. Validate guardrails and execute
        context = GuardrailContext(
            balance=summary["balance"],
            holdings=holdings,
            recent_trades=recent_trades,
            quotes=quotes_map,
        )

        executed = 0
        failed = 0
        for proposal in proposals:
            logger.info("[trade] PROPOSAL: %s %s x%d", proposal.side, proposal.symbol, proposal.quantity)

            result = validate(proposal, context, self._config)
            if not result.approved:
                logger.info("[guardrails] %s %s x%d -> REJECTED: %s",
                             proposal.side, proposal.symbol, proposal.quantity, result.reason)
                continue

            logger.info("[guardrails] %s %s x%d -> APPROVED",
                         proposal.side, proposal.symbol, proposal.quantity)

            try:
                trade_result = self._api.place_trade(proposal.side, proposal.symbol, proposal.quantity)
                logger.info("[execute] %s %s x%d @ $%.2f -> SUCCESS",
                             proposal.side, proposal.symbol, proposal.quantity,
                             trade_result["price_per_share"])
                executed += 1
            except ApiError as e:
                logger.error("[execute] %s %s x%d -> FAILED: %s",
                              proposal.side, proposal.symbol, proposal.quantity, e)
                failed += 1

        return {"proposed": len(proposals), "executed": executed, "failed": failed}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd agent && python -m pytest tests/test_trader.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/trader.py agent/tests/test_trader.py
git commit -m "feat(agent): add trader orchestrator with full tick lifecycle"
```

---

### Task 9: Timer Loop & Entry Point

**Files:**
- Create: `agent/agent/loop.py`
- Modify: `agent/agent/__main__.py`

- [ ] **Step 1: Write `agent/agent/loop.py`**

```python
# agent/agent/loop.py
import logging
import time

from agent.trader import Trader

logger = logging.getLogger(__name__)


def run_loop(trader: Trader, tick_interval: int, start_tick: int = 2):
    """Run the trading loop. Sleeps first since __main__ already runs tick 1."""
    tick_number = start_tick

    while True:
        logger.info("[loop] Next tick in %ds", tick_interval)
        time.sleep(tick_interval)

        logger.info("[tick:%d] Starting tick", tick_number)
        try:
            result = trader.tick()
            logger.info(
                "[tick:%d] Completed: %d proposed, %d executed, %d failed",
                tick_number, result["proposed"], result["executed"], result["failed"],
            )
        except Exception:
            logger.exception("[tick:%d] Tick failed with unhandled exception", tick_number)

        tick_number += 1
```

- [ ] **Step 2: Write the full `agent/agent/__main__.py`**

```python
# agent/agent/__main__.py
import logging
import sys

from agent.api_client import ApiClient, ApiError
from agent.config import load_config
from agent.loop import run_loop
from agent.ollama_client import OllamaClient, OllamaError
from agent.trader import Trader


def main():
    # 1. Load config
    try:
        config = load_config()
    except ValueError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        sys.exit(1)

    # 2. Set up logging
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-5s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logger = logging.getLogger(__name__)
    logger.info("LLM Trading Agent starting")
    logger.info("Model: %s | Tick interval: %ds | Watchlist: %s",
                 config.ollama_model, config.tick_interval, ",".join(config.watchlist))

    # 3. Verify API connectivity
    api = ApiClient(config.api_base_url, config.account_id)
    try:
        summary = api.get_account_summary()
        logger.info("Account verified: %s (balance: $%.2f)", config.account_id, summary["balance"])
    except ApiError as e:
        logger.error("Cannot reach backend API or account not found: %s", e)
        sys.exit(1)

    # 4. Verify Ollama connectivity
    llm = OllamaClient(
        model=config.ollama_model,
        base_url=config.ollama_base_url,
        temperature=config.ollama_temperature,
        timeout=config.ollama_timeout,
    )
    try:
        llm.verify_connection()
        logger.info("Ollama verified: model '%s' available", config.ollama_model)
    except OllamaError as e:
        logger.error("Cannot connect to Ollama or model not found: %s", e)
        sys.exit(1)

    # 5. Create trader and run first tick immediately
    trader = Trader(api, llm, config)
    logger.info("Running first tick immediately...")
    try:
        result = trader.tick()
        logger.info("First tick: %d proposed, %d executed, %d failed",
                     result["proposed"], result["executed"], result["failed"])
    except Exception:
        logger.exception("First tick failed, entering loop anyway")

    # 6. Enter tick loop
    logger.info("Entering tick loop (interval: %ds)", config.tick_interval)
    run_loop(trader, config.tick_interval)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Verify the module structure is importable**

Run: `cd agent && python -c "from agent.loop import run_loop; from agent.__main__ import main; print('OK')"`
Expected: Prints "OK"

- [ ] **Step 4: Commit**

```bash
git add agent/agent/loop.py agent/agent/__main__.py
git commit -m "feat(agent): add timer loop and entry point with startup validation"
```

---

### Task 10: Integration Smoke Test

**Files:**
- Create: `agent/tests/test_integration.py`

This test exercises the full tick lifecycle with mocked API and Ollama — verifying all modules wire together correctly.

- [ ] **Step 1: Write the integration test**

```python
# agent/tests/test_integration.py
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
```

- [ ] **Step 2: Run the integration tests**

Run: `cd agent && python -m pytest tests/test_integration.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 3: Run all agent tests together**

Run: `cd agent && python -m pytest -v`
Expected: All tests PASS (config: 5, api_client: 7, ollama_client: 8, parser: 13, guardrails: 6, trader: 5, integration: 4 = ~48 total).

- [ ] **Step 4: Commit**

```bash
git add agent/tests/test_integration.py
git commit -m "test(agent): add integration smoke test for full tick lifecycle"
```

---

### Task 11: Final Polish & Documentation

**Files:**
- Modify: `agent/CLAUDE.md` (update if needed)
- Verify: `agent/.env.example` matches all config values

- [ ] **Step 1: Copy .env.example to .env and set ACCOUNT_ID**

Create the agent's trading account via the running backend:

```bash
curl -X POST http://localhost:8000/api/accounts \
  -H "Content-Type: application/json" \
  -d '{"name": "LLM Trading Bot", "initial_balance": 100000}'
```

Copy the returned `id` into `agent/.env`:

```bash
cd agent && cp .env.example .env
# Edit .env and set ACCOUNT_ID to the UUID from above
```

- [ ] **Step 2: Run the agent manually to verify end-to-end**

Prerequisites: backend running (`uvicorn app.main:app --port 8000`), Ollama running, PostgreSQL running.

Run: `cd agent && python -m agent`

Expected: Agent starts, verifies API and Ollama connectivity, runs first tick, logs proposals and executions, then enters the tick loop.

- [ ] **Step 3: Run full test suite one final time**

Run: `cd agent && python -m pytest -v`
Expected: All tests PASS.

- [ ] **Step 4: Final commit**

```bash
git add -A agent/
git commit -m "feat(agent): complete LLM trading agent with autonomous tick loop"
```
