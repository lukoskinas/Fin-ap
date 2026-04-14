# Agent Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the LLM trading agent smarter and more autonomous — configurable persona, richer prompts, Finnhub-powered discovery, decoupled poll/think loop, and tick logging with fractional/dollar-amount trade support.

**Architecture:** Decouple the agent loop into fast polling (120s) and slower LLM calls (15min cooldown). Add a discovery module that programmatically scans a broader symbol pool and presents filtered candidates to the LLM. The LLM receives a system prompt from a user-editable `strategy.md` file. All trades support fractional shares and dollar amounts.

**Tech Stack:** Python 3.12, Ollama SDK, requests, pytest

**Spec:** `docs/superpowers/specs/2026-04-14-agent-improvements-design.md`

---

### File Map

**Modified:**
| File | Responsibility |
|------|---------------|
| `agent/config.py` | Add new config fields: strategy_file, llm_cooldown, discovery_*, trades_log_file |
| `agent/parser.py` | TradeProposal supports fractional quantity/dollar amount; extract reasoning from LLM response |
| `agent/api_client.py` | Add `get_profile()`; update `place_trade()` for quantity OR amount |
| `agent/ollama_client.py` | Accept system + user messages |
| `agent/prompt_builder.py` | Rewrite: separate system/user builders, discovery section, richer holdings |
| `agent/trader.py` | Split tick() into poll() + think(); wire discovery, tick logging, amount resolution |
| `agent/loop.py` | Call poll() every tick, think() on LLM cooldown |
| `agent/__main__.py` | Load strategy file, pass to Trader |

**New:**
| File | Responsibility |
|------|---------------|
| `agent/strategy.md` | Default trading persona (user-editable) |
| `agent/discovery.py` | Fetch quotes/profiles for scan list, apply numeric filter, return candidates |
| `agent/tick_log.py` | Append JSONL entries to trades_agent.log |

**Test files (modified):**
| File | Responsibility |
|------|---------------|
| `tests/test_config.py` | Test new config fields |
| `tests/test_parser.py` | Test fractional qty, amount, reasoning extraction |
| `tests/test_api_client.py` | Test get_profile, place_trade with amount |
| `tests/test_ollama_client.py` | Test system+user message passing |
| `tests/test_prompt_builder.py` | Test new system/user prompt builders |
| `tests/test_trader.py` | Test poll/think split, amount resolution |
| `tests/test_integration.py` | Test full poll→think cycle |

**Test files (new):**
| File | Responsibility |
|------|---------------|
| `tests/test_tick_log.py` | Test JSONL append, schema |
| `tests/test_discovery.py` | Test filtering, cooldown, profile fetching |

---

### Task 1: Config — New Fields

**Files:**
- Modify: `agent/config.py`
- Modify: `tests/test_config.py`
- Modify: `.env.example`

- [ ] **Step 1: Write failing tests for new config fields**

Add to `tests/test_config.py`:

```python
def test_new_defaults(self):
    with patch.dict(os.environ, _env(), clear=False):
        cfg = load_config()
        assert cfg.strategy_file == "strategy.md"
        assert cfg.llm_cooldown == 900
        assert cfg.discovery_symbols == []
        assert cfg.discovery_interval == 900
        assert cfg.discovery_min_change == 1.0
        assert cfg.trades_log_file == "trades_agent.log"

def test_new_fields_parsed_when_set(self):
    env = _env(
        STRATEGY_FILE="my_strategy.md",
        LLM_COOLDOWN="600",
        DISCOVERY_SYMBOLS="TSLA,META,NFLX",
        DISCOVERY_INTERVAL="1800",
        DISCOVERY_MIN_CHANGE="2.5",
        TRADES_LOG_FILE="my_trades.log",
    )
    with patch.dict(os.environ, env, clear=False):
        cfg = load_config()
        assert cfg.strategy_file == "my_strategy.md"
        assert cfg.llm_cooldown == 600
        assert cfg.discovery_symbols == ["TSLA", "META", "NFLX"]
        assert cfg.discovery_interval == 1800
        assert cfg.discovery_min_change == 2.5
        assert cfg.trades_log_file == "my_trades.log"

def test_empty_discovery_symbols_returns_empty_list(self):
    with patch.dict(os.environ, _env(DISCOVERY_SYMBOLS=""), clear=False):
        cfg = load_config()
        assert cfg.discovery_symbols == []

def test_tick_interval_default_changed(self):
    with patch.dict(os.environ, _env(), clear=False):
        cfg = load_config()
        assert cfg.tick_interval == 120
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_config.py -v`
Expected: FAIL — Config has no attribute `strategy_file`, etc.

- [ ] **Step 3: Implement config changes**

Update `agent/config.py` — add fields to the `Config` dataclass:

```python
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
    discovery_symbols: list[str]
    discovery_interval: int
    discovery_min_change: float

    # New: tick logging
    trades_log_file: str
```

Update `load_config()` — add the new fields at the end of the return:

```python
def load_config() -> Config:
    load_dotenv()

    discovery_raw = os.environ.get("DISCOVERY_SYMBOLS", "").strip()
    discovery_symbols = [s.strip() for s in discovery_raw.split(",") if s.strip()] if discovery_raw else []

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
        discovery_symbols=discovery_symbols,
        discovery_interval=int(os.environ.get("DISCOVERY_INTERVAL", "900")),
        discovery_min_change=float(os.environ.get("DISCOVERY_MIN_CHANGE", "1.0")),
        trades_log_file=os.environ.get("TRADES_LOG_FILE", "trades_agent.log"),
    )
```

Also update the existing `test_loads_valid_config` to expect `tick_interval == 120` (changed default) and update `_env()` helper to remove `"TICK_INTERVAL": "300"` or change it to `"120"`.

- [ ] **Step 4: Fix existing test for changed TICK_INTERVAL default**

In `tests/test_config.py`, update `_env()`:

```python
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
```

Update `test_loads_valid_config`:

```python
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
```

- [ ] **Step 5: Run all tests to verify they pass**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_config.py -v`
Expected: all PASS

- [ ] **Step 6: Update .env.example**

Add the new variables to `.env.example`:

```
# Strategy
STRATEGY_FILE=strategy.md

# LLM Cooldown
LLM_COOLDOWN=900

# Discovery (empty = disabled)
DISCOVERY_SYMBOLS=
DISCOVERY_INTERVAL=900
DISCOVERY_MIN_CHANGE=1.0

# Tick Logging
TRADES_LOG_FILE=trades_agent.log
```

- [ ] **Step 7: Commit**

```bash
git add agent/config.py tests/test_config.py .env.example
git commit -m "feat(agent): add config fields for strategy, discovery, LLM cooldown, tick log"
```

---

### Task 2: Strategy File

**Files:**
- Create: `agent/strategy.md`

- [ ] **Step 1: Create default strategy.md**

```markdown
You are a balanced paper-trading agent. You aim for steady, diversified growth
while managing risk carefully.

Entry rules:
- Buy stocks showing positive momentum with reasonable valuations
- Prefer dollar-amount orders (e.g. "invest $500 in NVDA") to keep position sizes balanced
- Diversify across sectors when possible

Exit rules:
- Sell positions that drop more than 8% below average cost
- Take partial profits when a position gains 15% or more

Risk management:
- Never concentrate more than 30% of portfolio value in a single stock
- Keep at least 25% of portfolio in cash
- Prefer smaller positions in volatile stocks
```

- [ ] **Step 2: Add to .gitignore exclusion**

Ensure `strategy.md` is NOT in `.gitignore` (it should be tracked). Check current `.gitignore`:

The current `.gitignore` has `trades_agent.log` would need to be added later. For now, just verify strategy.md isn't ignored.

- [ ] **Step 3: Commit**

```bash
git add agent/strategy.md
git commit -m "feat(agent): add default strategy.md trading persona"
```

---

### Task 3: Parser — Fractional Trades + Reasoning

**Files:**
- Modify: `agent/parser.py`
- Modify: `tests/test_parser.py`

- [ ] **Step 1: Write failing tests for new parser behavior**

Add to `tests/test_parser.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_parser.py -v`
Expected: FAIL — `TradeProposal` has no `amount` field, `parse_response` not defined

- [ ] **Step 3: Implement parser changes**

Rewrite `agent/parser.py`:

```python
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MAX_QUANTITY = 10_000
MAX_AMOUNT = 1_000_000
VALID_SIDES = {"BUY", "SELL"}


@dataclass(frozen=True)
class TradeProposal:
    side: str
    symbol: str
    quantity: float | None = None
    amount: float | None = None

    def __post_init__(self):
        if (self.quantity is None) == (self.amount is None):
            raise ValueError("Exactly one of quantity or amount must be set")

    def resolve(self, price: float) -> "TradeProposal":
        """Return a proposal with quantity always set (computed from amount/price if needed)."""
        if self.quantity is not None:
            return self
        resolved_qty = self.amount / price
        return TradeProposal(side=self.side, symbol=self.symbol, quantity=resolved_qty)


def _extract_trade_list(data) -> list | None:
    """Extract a list of trade dicts from various JSON shapes."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if len(data) == 1:
            val = next(iter(data.values()))
            if isinstance(val, list):
                return val
        if "trades" in data and isinstance(data["trades"], list):
            return data["trades"]
    return None


def _parse_single_trade(i: int, item: dict, valid_symbols: set[str]) -> TradeProposal | None:
    if not isinstance(item, dict):
        logger.warning("[parse] Trade %d is not a dict: %s", i, type(item).__name__)
        return None

    side = item.get("side")
    symbol = item.get("symbol")
    quantity_raw = item.get("quantity")
    amount_raw = item.get("amount")

    # Validate side
    if side not in VALID_SIDES:
        logger.warning("[parse] Trade %d rejected: invalid side '%s'", i, side)
        return None

    # Validate symbol
    if not isinstance(symbol, str) or symbol not in valid_symbols:
        logger.warning("[parse] Trade %d rejected: unknown symbol '%s'", i, symbol)
        return None

    # Must have exactly one of quantity or amount
    has_quantity = quantity_raw is not None
    has_amount = amount_raw is not None

    if has_quantity == has_amount:
        logger.warning("[parse] Trade %d rejected: must have exactly one of quantity or amount", i)
        return None

    if has_quantity:
        try:
            quantity = float(quantity_raw)
        except (TypeError, ValueError):
            logger.warning("[parse] Trade %d rejected: invalid quantity '%s'", i, quantity_raw)
            return None
        if quantity <= 0 or quantity > MAX_QUANTITY:
            logger.warning("[parse] Trade %d rejected: quantity %.2f out of range", i, quantity)
            return None
        return TradeProposal(side=side, symbol=symbol, quantity=quantity)

    # amount path
    try:
        amount = float(amount_raw)
    except (TypeError, ValueError):
        logger.warning("[parse] Trade %d rejected: invalid amount '%s'", i, amount_raw)
        return None
    if amount <= 0 or amount > MAX_AMOUNT:
        logger.warning("[parse] Trade %d rejected: amount %.2f out of range", i, amount)
        return None
    return TradeProposal(side=side, symbol=symbol, amount=amount)


def parse_trades(data, valid_symbols: set[str]) -> list[TradeProposal]:
    trade_list = _extract_trade_list(data)
    if trade_list is None:
        logger.warning("[parse] Could not extract trade list from response: %s", type(data).__name__)
        return []

    proposals = []
    for i, item in enumerate(trade_list):
        proposal = _parse_single_trade(i, item, valid_symbols)
        if proposal is not None:
            proposals.append(proposal)
    return proposals


def parse_response(data, valid_symbols: set[str]) -> tuple[str, list[TradeProposal]]:
    """Parse full LLM response: extract reasoning + trade proposals."""
    reasoning = ""
    if isinstance(data, dict):
        raw_reasoning = data.get("reasoning")
        if isinstance(raw_reasoning, str):
            reasoning = raw_reasoning

    proposals = parse_trades(data, valid_symbols)
    return reasoning, proposals
```

- [ ] **Step 4: Update existing parser tests for new TradeProposal signature**

The existing tests create `TradeProposal(side="BUY", symbol="AAPL", quantity=5)`. Since `quantity` is now `float | None` with default `None`, and the tests pass it as a keyword arg, they still construct fine. But the equality check `result[0] == TradeProposal(side="BUY", symbol="AAPL", quantity=5)` will now compare `int(5) == float(5.0)` for the quantity field — these are equal in Python but the parsed result will have `float(5.0)`. Update the one exact-equality test:

In `test_parses_wrapped_object`:
```python
def test_parses_wrapped_object(self):
    data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}
    valid_symbols = {"AAPL", "MSFT"}
    result = parse_trades(data, valid_symbols)
    assert len(result) == 1
    assert result[0] == TradeProposal(side="BUY", symbol="AAPL", quantity=5.0)
```

The `test_rejects_missing_fields` test checks for missing quantity — now it should also pass because neither quantity nor amount is present. That behavior is already correct.

The `test_coerces_float_quantity_to_int` test should change to verify float is preserved:
```python
def test_preserves_float_quantity(self):
    data = {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5.0}]}
    result = parse_trades(data, {"AAPL"})
    assert len(result) == 1
    assert result[0].quantity == 5.0
```

- [ ] **Step 5: Run all parser tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_parser.py -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add agent/parser.py tests/test_parser.py
git commit -m "feat(agent): support fractional quantity and dollar-amount trades in parser"
```

---

### Task 4: API Client — get_profile + Fractional place_trade

**Files:**
- Modify: `agent/api_client.py`
- Modify: `tests/test_api_client.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/test_api_client.py`:

```python
class TestGetProfile:
    def test_returns_profile(self):
        profile = {"symbol": "AAPL", "name": "Apple Inc", "sector": "Technology",
                   "logo": "https://example.com/logo.png", "currency": "USD", "exchange": "NASDAQ"}
        with patch("agent.api_client.requests.get", return_value=_mock_response(200, profile)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_profile("AAPL")
            assert result["name"] == "Apple Inc"
            assert result["sector"] == "Technology"

    def test_returns_none_on_404(self):
        with patch("agent.api_client.requests.get", return_value=_mock_response(404)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_profile("ZZZZ")
            assert result is None


class TestPlaceTradeWithAmount:
    def test_places_trade_with_quantity(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
            "side": "BUY", "quantity": 2.5, "price_per_share": 182.5,
            "total_cost": 456.25, "created_at": "2026-04-14T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "AAPL", quantity=2.5)
            body = mock.call_args[1]["json"]
            assert body["quantity"] == 2.5
            assert "amount" not in body

    def test_places_trade_with_amount(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "NVDA",
            "side": "BUY", "quantity": 3.5, "price_per_share": 142.85,
            "total_cost": 500.0, "created_at": "2026-04-14T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "NVDA", amount=500.0)
            body = mock.call_args[1]["json"]
            assert body["amount"] == 500.0
            assert "quantity" not in body
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_api_client.py -v`
Expected: FAIL — `get_profile` not defined, `place_trade` doesn't accept `amount` kwarg

- [ ] **Step 3: Implement API client changes**

Update `agent/api_client.py`:

Add `get_profile` method:

```python
def get_profile(self, symbol: str) -> dict | None:
    resp = requests.get(
        f"{self._base_url}/stocks/{symbol}/profile",
        timeout=self._timeout,
    )
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise ApiError(f"Failed to get profile for {symbol}: {resp.text}", resp.status_code)
    return resp.json()
```

Replace the existing `place_trade` method:

```python
def place_trade(self, side: str, symbol: str, *,
                quantity: float | None = None, amount: float | None = None) -> dict:
    body = {
        "account_id": self._account_id,
        "symbol": symbol,
        "side": side,
    }
    if quantity is not None:
        body["quantity"] = quantity
    if amount is not None:
        body["amount"] = amount

    resp = requests.post(
        f"{self._base_url}/trades",
        json=body,
        timeout=self._timeout,
    )
    if resp.status_code not in (200, 201):
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise ApiError(f"Trade failed: {detail}", resp.status_code)
    return resp.json()
```

Note: `place_trade` now uses keyword-only args (`*`) for `quantity` and `amount`.

- [ ] **Step 4: Update existing place_trade test**

The existing `TestPlaceTrade.test_places_trade` calls `client.place_trade("BUY", "AAPL", 5)` — this is a positional arg that will break with the new keyword-only signature. Update it:

```python
class TestPlaceTrade:
    def test_places_trade(self):
        trade_resp = {
            "id": "abc", "account_id": ACCOUNT_ID, "symbol": "AAPL",
            "side": "BUY", "quantity": 5, "price_per_share": 182.5,
            "total_cost": 912.5, "created_at": "2026-03-19T10:00:00Z",
        }
        with patch("agent.api_client.requests.post", return_value=_mock_response(201, trade_resp)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.place_trade("BUY", "AAPL", quantity=5)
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
                client.place_trade("BUY", "AAPL", quantity=9999)
```

- [ ] **Step 5: Run all API client tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_api_client.py -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add agent/api_client.py tests/test_api_client.py
git commit -m "feat(agent): add get_profile and support amount-based trades in API client"
```

---

### Task 5: Ollama Client — System + User Messages

**Files:**
- Modify: `agent/ollama_client.py`
- Modify: `tests/test_ollama_client.py`

- [ ] **Step 1: Write failing test for system+user messages**

Add to `tests/test_ollama_client.py`:

```python
def test_passes_system_and_user_messages(self):
    mock_response = {"message": {"content": '{"trades": []}'}}
    with patch("agent.ollama_client.ollama.Client") as MockClient:
        mock_chat = MockClient.return_value.chat
        mock_chat.return_value = mock_response
        client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
        client.chat("user prompt", system="system prompt")
        mock_chat.assert_called_once_with(
            model="mistral-nemo:latest",
            messages=[
                {"role": "system", "content": "system prompt"},
                {"role": "user", "content": "user prompt"},
            ],
            format="json",
            options={"temperature": 0.3, "num_ctx": 8192},
        )

def test_omits_system_message_when_none(self):
    mock_response = {"message": {"content": '{"trades": []}'}}
    with patch("agent.ollama_client.ollama.Client") as MockClient:
        mock_chat = MockClient.return_value.chat
        mock_chat.return_value = mock_response
        client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
        client.chat("user prompt")
        mock_chat.assert_called_once_with(
            model="mistral-nemo:latest",
            messages=[{"role": "user", "content": "user prompt"}],
            format="json",
            options={"temperature": 0.3, "num_ctx": 8192},
        )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_ollama_client.py::TestChat::test_passes_system_and_user_messages -v`
Expected: FAIL — `chat()` doesn't accept `system` kwarg

- [ ] **Step 3: Update ollama_client.py**

Update the `chat` method signature and message building:

```python
def chat(self, prompt: str, *, system: str | None = None) -> dict:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    start = time.time()
    try:
        response = self._client.chat(
            model=self._model,
            messages=messages,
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
```

- [ ] **Step 4: Update existing test_passes_correct_params**

The existing test checks that messages is `[{"role": "user", "content": "my prompt"}]` — this still works since `system` defaults to None. No change needed.

- [ ] **Step 5: Run all ollama tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_ollama_client.py -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add agent/ollama_client.py tests/test_ollama_client.py
git commit -m "feat(agent): support system + user messages in Ollama client"
```

---

### Task 6: Tick Log Module

**Files:**
- Create: `agent/tick_log.py`
- Create: `tests/test_tick_log.py`

- [ ] **Step 1: Write tests**

Create `tests/test_tick_log.py`:

```python
import json
import os
import tempfile

from agent.tick_log import write_tick_entry


class TestWriteTickEntry:
    def test_appends_jsonl_entry(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
            path = f.name

        try:
            entry = {
                "timestamp": "2026-04-14T15:30:00Z",
                "reasoning": "Test reasoning",
                "proposals": [{"side": "BUY", "symbol": "AAPL", "amount": 500}],
                "executed": [],
                "rejected": [],
                "failed": [],
                "portfolio_snapshot": {"cash": 10000, "total_value": 15000, "total_pnl_percent": 5.0},
            }
            write_tick_entry(path, entry)

            with open(path) as f:
                lines = f.readlines()
            assert len(lines) == 1
            parsed = json.loads(lines[0])
            assert parsed["reasoning"] == "Test reasoning"
            assert parsed["proposals"][0]["symbol"] == "AAPL"
        finally:
            os.unlink(path)

    def test_appends_multiple_entries(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
            path = f.name

        try:
            entry1 = {"timestamp": "2026-04-14T15:30:00Z", "reasoning": "First"}
            entry2 = {"timestamp": "2026-04-14T15:45:00Z", "reasoning": "Second"}
            write_tick_entry(path, entry1)
            write_tick_entry(path, entry2)

            with open(path) as f:
                lines = f.readlines()
            assert len(lines) == 2
            assert json.loads(lines[0])["reasoning"] == "First"
            assert json.loads(lines[1])["reasoning"] == "Second"
        finally:
            os.unlink(path)

    def test_creates_file_if_missing(self):
        path = tempfile.mktemp(suffix=".log")
        try:
            write_tick_entry(path, {"timestamp": "2026-04-14T15:30:00Z"})
            assert os.path.exists(path)
            with open(path) as f:
                assert len(f.readlines()) == 1
        finally:
            if os.path.exists(path):
                os.unlink(path)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_tick_log.py -v`
Expected: FAIL — `agent.tick_log` module not found

- [ ] **Step 3: Implement tick_log.py**

Create `agent/tick_log.py`:

```python
import json
import logging

logger = logging.getLogger(__name__)


def write_tick_entry(path: str, entry: dict) -> None:
    """Append a single JSONL entry to the tick log file."""
    line = json.dumps(entry, default=str)
    try:
        with open(path, "a") as f:
            f.write(line + "\n")
    except OSError as e:
        logger.error("[tick_log] Failed to write to %s: %s", path, e)
```

- [ ] **Step 4: Run tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_tick_log.py -v`
Expected: all PASS

- [ ] **Step 5: Add trades_agent.log to .gitignore**

Append to `.gitignore`:

```
trades_agent.log
```

- [ ] **Step 6: Commit**

```bash
git add agent/tick_log.py tests/test_tick_log.py .gitignore
git commit -m "feat(agent): add JSONL tick log module"
```

---

### Task 7: Discovery Module

**Files:**
- Create: `agent/discovery.py`
- Create: `tests/test_discovery.py`

- [ ] **Step 1: Write tests**

Create `tests/test_discovery.py`:

```python
import time
from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery


def _mock_api():
    api = MagicMock()
    api.get_quote.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5},
        "META": {"symbol": "META", "price": 500.0, "percent_change": 0.3},
        "NFLX": {"symbol": "NFLX", "price": 600.0, "percent_change": -2.1},
    }.get(symbol)
    api.get_profile.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "name": "Tesla Inc", "sector": "Consumer Cyclical", "exchange": "NASDAQ"},
        "META": {"symbol": "META", "name": "Meta Platforms", "sector": "Technology", "exchange": "NASDAQ"},
        "NFLX": {"symbol": "NFLX", "name": "Netflix Inc", "sector": "Communication Services", "exchange": "NASDAQ"},
    }.get(symbol)
    return api


class TestDiscoveryRun:
    def test_filters_by_min_change(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA", "META", "NFLX"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        # TSLA: 3.5% > 1.0, META: 0.3% < 1.0, NFLX: -2.1% abs > 1.0
        symbols = [c["symbol"] for c in candidates]
        assert "TSLA" in symbols
        assert "NFLX" in symbols
        assert "META" not in symbols

    def test_excludes_held_symbols(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA", "META", "NFLX"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols={"TSLA"})
        symbols = [c["symbol"] for c in candidates]
        assert "TSLA" not in symbols

    def test_skips_symbols_with_no_quote(self):
        api = _mock_api()
        api.get_quote.side_effect = lambda symbol: None  # all return None
        disc = Discovery(api, symbols=["TSLA"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert candidates == []

    def test_skips_symbols_with_api_error(self):
        api = _mock_api()
        api.get_quote.side_effect = ApiError("rate limited", 429)
        disc = Discovery(api, symbols=["TSLA"], min_change=1.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert candidates == []

    def test_includes_profile_data(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert len(candidates) == 1
        assert candidates[0]["name"] == "Tesla Inc"
        assert candidates[0]["sector"] == "Consumer Cyclical"

    def test_profile_failure_still_includes_candidate(self):
        api = _mock_api()
        api.get_profile.side_effect = ApiError("not found", 404)
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)
        candidates = disc.run(held_symbols=set())
        assert len(candidates) == 1
        assert candidates[0]["name"] == ""
        assert candidates[0]["sector"] == ""


class TestDiscoveryCooldown:
    def test_respects_cooldown(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=900)

        # First run: should fetch
        result1 = disc.maybe_run(held_symbols=set())
        assert result1 is not None
        assert len(result1) == 1

        # Immediate second run: should return None (cooldown)
        result2 = disc.maybe_run(held_symbols=set())
        assert result2 is None

    def test_runs_after_cooldown_expires(self):
        api = _mock_api()
        disc = Discovery(api, symbols=["TSLA"], min_change=0.0, interval=1)

        result1 = disc.maybe_run(held_symbols=set())
        assert result1 is not None

        time.sleep(1.1)

        result2 = disc.maybe_run(held_symbols=set())
        assert result2 is not None

    def test_disabled_when_no_symbols(self):
        api = _mock_api()
        disc = Discovery(api, symbols=[], min_change=1.0, interval=900)
        result = disc.maybe_run(held_symbols=set())
        assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_discovery.py -v`
Expected: FAIL — `agent.discovery` module not found

- [ ] **Step 3: Implement discovery.py**

Create `agent/discovery.py`:

```python
import logging
import time

from agent.api_client import ApiClient, ApiError

logger = logging.getLogger(__name__)


class Discovery:
    def __init__(self, api: ApiClient, symbols: list[str], min_change: float, interval: int):
        self._api = api
        self._symbols = symbols
        self._min_change = min_change
        self._interval = interval
        self._last_run: float = 0

    def run(self, held_symbols: set[str]) -> list[dict]:
        """Fetch quotes/profiles for discovery symbols, filter by min daily change."""
        candidates = []

        for symbol in self._symbols:
            if symbol in held_symbols:
                continue

            try:
                quote = self._api.get_quote(symbol)
            except ApiError as e:
                logger.warning("[discovery] Quote failed for %s: %s", symbol, e)
                continue

            if quote is None:
                continue

            pct_change = quote.get("percent_change", 0)
            if abs(pct_change) < self._min_change:
                continue

            # Fetch profile (optional enrichment)
            name = ""
            sector = ""
            try:
                profile = self._api.get_profile(symbol)
                if profile:
                    name = profile.get("name", "")
                    sector = profile.get("sector", "")
            except ApiError:
                logger.warning("[discovery] Profile failed for %s, continuing without", symbol)

            candidates.append({
                "symbol": symbol,
                "price": quote["price"],
                "percent_change": pct_change,
                "name": name,
                "sector": sector,
            })

        logger.info("[discovery] Scanned %d symbols, found %d candidates",
                    len(self._symbols), len(candidates))
        return candidates

    def maybe_run(self, held_symbols: set[str]) -> list[dict] | None:
        """Run discovery if cooldown has expired. Returns None if skipped."""
        if not self._symbols:
            return None

        now = time.monotonic()
        if now - self._last_run < self._interval:
            return None

        self._last_run = now
        return self.run(held_symbols)
```

- [ ] **Step 4: Run tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_discovery.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agent/discovery.py tests/test_discovery.py
git commit -m "feat(agent): add Finnhub-powered discovery module"
```

---

### Task 8: Prompt Builder — System/User Split + Discovery

**Files:**
- Modify: `agent/prompt_builder.py`
- Modify: `tests/test_prompt_builder.py`

- [ ] **Step 1: Write tests for new prompt builder**

Rewrite `tests/test_prompt_builder.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_prompt_builder.py -v`
Expected: FAIL — `build_system_prompt` and `build_user_prompt` not found

- [ ] **Step 3: Implement new prompt builder**

Rewrite `agent/prompt_builder.py`:

```python
import logging

logger = logging.getLogger(__name__)

DEFAULT_STRATEGY = """You are a balanced paper-trading agent. Analyze the market data presented \
and make careful trading decisions. Diversify positions, manage risk, and aim for steady growth."""


def _fmt_currency(value: float) -> str:
    return f"${value:,.2f}"


def _fmt_percent(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_system_prompt(strategy_text: str) -> str:
    strategy = strategy_text.strip() if strategy_text.strip() else DEFAULT_STRATEGY

    lines = [
        strategy,
        "",
        "OUTPUT FORMAT:",
        "Respond ONLY with valid JSON. No explanation outside the JSON.",
        "",
        '{',
        '  "reasoning": "Brief explanation of your analysis and decisions",',
        '  "trades": [',
        '    {"side": "BUY"|"SELL", "symbol": "...", "quantity": N}',
        '    or',
        '    {"side": "BUY"|"SELL", "symbol": "...", "amount": N}',
        '  ]',
        '}',
        "",
        "TRADE FORMAT:",
        '- Use "amount" for dollar-amount orders (e.g. {"amount": 500} to invest $500). Best for buys.',
        '- Use "quantity" for share-count orders (e.g. {"quantity": 2.5} for 2.5 shares). Best for sells.',
        "- Provide exactly one of quantity or amount per trade, not both.",
        '- Use an empty array if no trades: {"trades": [], "reasoning": "..."}',
        "",
        "CONSTRAINTS:",
        "- Only trade symbols listed in the market data below.",
        "- Only trade if you have conviction based on the data and your strategy.",
    ]
    return "\n".join(lines)


def build_user_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
    discovery: list[dict] | None = None,
) -> str:
    total_value = summary.get("portfolio_value", 0) + summary["balance"]
    lines = [
        f"ACCOUNT: {_fmt_currency(summary['balance'])} cash"
        f" | Portfolio value: {_fmt_currency(total_value)}"
        f" | Total P&L: {_fmt_percent(summary['total_pnl_percent'])}",
        "",
    ]

    # Holdings
    lines.append("HOLDINGS:")
    if holdings:
        for h in holdings:
            lines.append(
                f"  {h['symbol']}: {h['quantity']} shares @ avg {_fmt_currency(h['avg_cost_basis'])}"
                f" | now {_fmt_currency(h['current_price'])}"
                f" | P&L: {_fmt_currency(h['unrealized_pnl'])} ({_fmt_percent(h['unrealized_pnl_percent'])})"
            )
    else:
        lines.append("  No current holdings.")
    lines.append("")

    # Watchlist quotes
    if watchlist_quotes:
        lines.append("WATCHLIST:")
        for symbol, q in watchlist_quotes.items():
            lines.append(f"  {symbol}: {_fmt_currency(q['price'])} ({_fmt_percent(q['percent_change'])})")
        lines.append("")

    # Discovery candidates
    if discovery:
        lines.append("DISCOVERY CANDIDATES (new opportunities found by market scan):")
        for c in discovery:
            label = c["symbol"]
            if c.get("name"):
                label += f" ({c['name']})"
            if c.get("sector"):
                label += f" [{c['sector']}]"
            lines.append(
                f"  {label}: {_fmt_currency(c['price'])} ({_fmt_percent(c['percent_change'])})"
            )
        lines.append("")

    # Recent trades
    lines.append("RECENT TRADES:")
    if recent_trades:
        for t in recent_trades:
            date = t["created_at"][:10] if isinstance(t["created_at"], str) else str(t["created_at"])[:10]
            lines.append(
                f"  {date} {t['side']} {t['symbol']} x{t['quantity']} @ {_fmt_currency(t['price_per_share'])}"
            )
    else:
        lines.append("  No recent trades.")

    prompt = "\n".join(lines)
    logger.debug("[prompt] User prompt:\n%s", prompt)
    return prompt
```

- [ ] **Step 4: Run tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_prompt_builder.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agent/prompt_builder.py tests/test_prompt_builder.py
git commit -m "feat(agent): rewrite prompt builder with system/user split and discovery section"
```

---

### Task 9: Trader — Poll/Think Split

**Files:**
- Modify: `agent/trader.py`
- Modify: `tests/test_trader.py`

- [ ] **Step 1: Write tests for new Trader**

Rewrite `tests/test_trader.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_trader.py -v`
Expected: FAIL — Trader constructor changed, no `poll`/`think` methods

- [ ] **Step 3: Implement new Trader**

Rewrite `agent/trader.py`:

```python
import logging
from datetime import datetime, timezone

from agent.api_client import ApiClient, ApiError
from agent.discovery import Discovery
from agent.guardrails import GuardrailContext, validate
from agent.ollama_client import OllamaClient, OllamaError
from agent.parser import parse_response
from agent.prompt_builder import build_system_prompt, build_user_prompt
from agent.tick_log import write_tick_entry

logger = logging.getLogger(__name__)


class Trader:
    def __init__(self, api: ApiClient, llm: OllamaClient, config,
                 strategy_text: str, discovery: Discovery):
        self._api = api
        self._llm = llm
        self._config = config
        self._strategy_text = strategy_text
        self._discovery = discovery

        # State populated by poll()
        self._summary: dict | None = None
        self._holdings: list[dict] = []
        self._recent_trades: list[dict] = []
        self._watchlist_quotes: dict[str, dict] = {}
        self._quotes_map: dict[str, float] = {}
        self._discovery_candidates: list[dict] | None = None
        self._polled = False

    def poll(self):
        """Fast cycle: fetch account state, quotes, and optionally run discovery."""
        self._summary = self._api.get_account_summary()
        portfolio = self._api.get_portfolio()
        self._holdings = portfolio["holdings"]
        self._recent_trades = self._api.get_recent_trades(limit=self._config.recent_trades_limit)

        held_symbols = {h["symbol"] for h in self._holdings}
        logger.info("[poll] Portfolio: %s cash, %d holdings, P&L %+.1f%%",
                    f"${self._summary['balance']:,.2f}", len(self._holdings),
                    self._summary["total_pnl_percent"])

        # Build quotes map from holdings
        self._quotes_map = {}
        for h in self._holdings:
            self._quotes_map[h["symbol"]] = h["current_price"]

        # Fetch watchlist quotes
        self._watchlist_quotes = {}
        for symbol in self._config.watchlist:
            if symbol in held_symbols:
                continue
            try:
                quote = self._api.get_quote(symbol)
                if quote:
                    self._watchlist_quotes[symbol] = {
                        "price": quote["price"],
                        "percent_change": quote.get("percent_change", 0),
                    }
                    self._quotes_map[symbol] = quote["price"]
            except ApiError as e:
                logger.warning("[poll] Quote failed for %s: %s", symbol, e)

        # Discovery
        candidates = self._discovery.maybe_run(held_symbols=held_symbols)
        if candidates is not None:
            self._discovery_candidates = candidates
            for c in candidates:
                self._quotes_map[c["symbol"]] = c["price"]
            logger.info("[poll] Discovery found %d candidates", len(candidates))

        logger.info("[poll] Quotes: %s",
                    " ".join(f"{s}=${p:.2f}" for s, p in self._quotes_map.items()))
        self._polled = True

    def think(self) -> dict:
        """Slow cycle: build prompt, call LLM, validate, execute trades."""
        if not self._polled:
            raise RuntimeError("Must call poll() before think()")

        # Build prompt
        system_prompt = build_system_prompt(self._strategy_text)
        user_prompt = build_user_prompt(
            self._summary,
            self._holdings,
            self._watchlist_quotes,
            self._recent_trades,
            discovery=self._discovery_candidates,
        )

        # Call LLM
        try:
            response_data = self._llm.chat(user_prompt, system=system_prompt)
        except OllamaError as e:
            logger.error("[think] LLM call failed: %s", e)
            return {"proposed": 0, "executed": 0, "failed": 0, "skipped": True}

        # Parse response
        held_symbols = {h["symbol"] for h in self._holdings}
        discovery_symbols = {c["symbol"] for c in (self._discovery_candidates or [])}
        valid_symbols = held_symbols | set(self._config.watchlist) | discovery_symbols

        reasoning, proposals = parse_response(response_data, valid_symbols)
        logger.info("[think] Reasoning: %s", reasoning[:200] if reasoning else "(none)")
        logger.info("[think] Parsed %d trade proposals", len(proposals))

        # Validate and execute
        context = GuardrailContext(
            balance=self._summary["balance"],
            holdings=self._holdings,
            recent_trades=self._recent_trades,
            quotes=self._quotes_map,
        )

        executed_log = []
        rejected_log = []
        failed_log = []

        for proposal in proposals:
            # Resolve amount-based proposals to quantity for guardrails
            price = self._quotes_map.get(proposal.symbol)
            if price is None:
                logger.warning("[think] No price for %s, skipping", proposal.symbol)
                rejected_log.append({"side": proposal.side, "symbol": proposal.symbol,
                                     "reason": "No price available"})
                continue

            resolved = proposal.resolve(price)
            log_entry = {"side": proposal.side, "symbol": proposal.symbol}
            if proposal.amount is not None:
                log_entry["amount"] = proposal.amount
            else:
                log_entry["quantity"] = proposal.quantity

            logger.info("[think] PROPOSAL: %s %s (qty=%.2f)",
                        proposal.side, proposal.symbol, resolved.quantity)

            result = validate(resolved, context, self._config)
            if not result.approved:
                logger.info("[think] %s %s -> REJECTED: %s",
                            proposal.side, proposal.symbol, result.reason)
                rejected_log.append({**log_entry, "reason": result.reason})
                continue

            logger.info("[think] %s %s -> APPROVED", proposal.side, proposal.symbol)

            try:
                if proposal.amount is not None:
                    trade_result = self._api.place_trade(proposal.side, proposal.symbol,
                                                         amount=proposal.amount)
                else:
                    trade_result = self._api.place_trade(proposal.side, proposal.symbol,
                                                         quantity=proposal.quantity)
                logger.info("[think] %s %s @ $%.2f -> SUCCESS",
                            proposal.side, proposal.symbol, trade_result["price_per_share"])
                exec_entry = {**log_entry, "price": trade_result["price_per_share"]}
                if proposal.amount is not None:
                    exec_entry["quantity_filled"] = trade_result.get("quantity", resolved.quantity)
                executed_log.append(exec_entry)
            except ApiError as e:
                logger.error("[think] %s %s -> FAILED: %s", proposal.side, proposal.symbol, e)
                failed_log.append({**log_entry, "error": str(e)})

        # Write tick log
        tick_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reasoning": reasoning,
            "proposals": [
                {"side": p.side, "symbol": p.symbol,
                 **({"amount": p.amount} if p.amount is not None else {"quantity": p.quantity})}
                for p in proposals
            ],
            "executed": executed_log,
            "rejected": rejected_log,
            "failed": failed_log,
            "portfolio_snapshot": {
                "cash": self._summary["balance"],
                "total_value": self._summary.get("portfolio_value", 0) + self._summary["balance"],
                "total_pnl_percent": self._summary["total_pnl_percent"],
            },
        }
        write_tick_entry(self._config.trades_log_file, tick_entry)

        # Clear discovery candidates after they've been acted on
        self._discovery_candidates = None

        return {
            "proposed": len(proposals),
            "executed": len(executed_log),
            "failed": len(failed_log),
        }
```

- [ ] **Step 4: Run trader tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_trader.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agent/trader.py tests/test_trader.py
git commit -m "feat(agent): split Trader into poll/think with discovery, amount trades, tick logging"
```

---

### Task 10: Loop + Main — Wire Everything Up

**Files:**
- Modify: `agent/loop.py`
- Modify: `agent/__main__.py`

- [ ] **Step 1: Update loop.py**

Rewrite `agent/loop.py`:

```python
import logging
import time

from agent.trader import Trader

logger = logging.getLogger(__name__)


def run_loop(trader: Trader, tick_interval: int, llm_cooldown: int):
    """Run the agent loop. poll() runs every tick, think() runs on LLM cooldown."""
    tick_number = 2  # __main__ already runs tick 1
    last_think_time = time.monotonic()  # first think already happened in __main__

    while True:
        logger.info("[loop] Next poll in %ds", tick_interval)
        time.sleep(tick_interval)

        logger.info("[tick:%d] Polling", tick_number)
        try:
            trader.poll()
        except Exception:
            logger.exception("[tick:%d] Poll failed", tick_number)
            tick_number += 1
            continue

        now = time.monotonic()
        if now - last_think_time >= llm_cooldown:
            logger.info("[tick:%d] LLM cooldown expired, running think()", tick_number)
            try:
                result = trader.think()
                logger.info("[tick:%d] Think: %d proposed, %d executed, %d failed",
                            tick_number, result["proposed"], result["executed"], result["failed"])
            except Exception:
                logger.exception("[tick:%d] Think failed", tick_number)
            last_think_time = time.monotonic()
        else:
            remaining = llm_cooldown - (now - last_think_time)
            logger.info("[tick:%d] LLM cooldown: %.0fs remaining", tick_number, remaining)

        tick_number += 1
```

- [ ] **Step 2: Update __main__.py**

Rewrite `agent/__main__.py`:

```python
import logging
import os
import sys

from agent.api_client import ApiClient, ApiError
from agent.config import load_config
from agent.discovery import Discovery
from agent.loop import run_loop
from agent.ollama_client import OllamaClient, OllamaError
from agent.trader import Trader


def _load_strategy(path: str) -> str:
    """Load strategy text from file. Returns empty string if file not found."""
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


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
    logger.info("Model: %s | Poll interval: %ds | LLM cooldown: %ds | Watchlist: %s",
                config.ollama_model, config.tick_interval, config.llm_cooldown,
                ",".join(config.watchlist))

    # 3. Load strategy
    strategy_text = _load_strategy(config.strategy_file)
    if strategy_text:
        logger.info("Strategy loaded from %s (%d chars)", config.strategy_file, len(strategy_text))
    else:
        logger.info("No strategy file found at %s, using default persona", config.strategy_file)

    # 4. Verify API connectivity
    api = ApiClient(config.api_base_url, config.account_id)
    try:
        summary = api.get_account_summary()
        logger.info("Account verified: %s (balance: $%.2f)", config.account_id, summary["balance"])
    except ApiError as e:
        logger.error("Cannot reach backend API or account not found: %s", e)
        sys.exit(1)

    # 5. Verify Ollama connectivity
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

    # 6. Create discovery
    discovery = Discovery(
        api=api,
        symbols=config.discovery_symbols,
        min_change=config.discovery_min_change,
        interval=config.discovery_interval,
    )
    if config.discovery_symbols:
        logger.info("Discovery enabled: %d symbols, interval %ds",
                    len(config.discovery_symbols), config.discovery_interval)
    else:
        logger.info("Discovery disabled (no DISCOVERY_SYMBOLS configured)")

    # 7. Create trader and run first tick immediately
    trader = Trader(api, llm, config, strategy_text=strategy_text, discovery=discovery)
    logger.info("Running first tick (poll + think)...")
    try:
        trader.poll()
        result = trader.think()
        logger.info("First tick: %d proposed, %d executed, %d failed",
                    result["proposed"], result["executed"], result["failed"])
    except Exception:
        logger.exception("First tick failed, entering loop anyway")

    # 8. Enter loop
    logger.info("Entering loop (poll every %ds, LLM every %ds)",
                config.tick_interval, config.llm_cooldown)
    run_loop(trader, config.tick_interval, config.llm_cooldown)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run full test suite to catch regressions**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest -v`
Expected: all PASS (integration tests may need updating — see Task 11)

- [ ] **Step 4: Commit**

```bash
git add agent/loop.py agent/__main__.py
git commit -m "feat(agent): update loop for poll/think split, load strategy in main"
```

---

### Task 11: Integration Tests + Guardrails Test Fixups

**Files:**
- Modify: `tests/test_integration.py`
- Modify: `tests/test_guardrails.py`

- [ ] **Step 1: Update integration tests**

Rewrite `tests/test_integration.py`:

```python
from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery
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
    cfg.trades_log_file = "/dev/null"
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
                        strategy_text="test strategy", discovery=_mock_discovery())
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
```

- [ ] **Step 2: Update guardrails test imports**

The guardrails tests create `TradeProposal(side="BUY", symbol="AAPL", quantity=100)` etc. Since `quantity` is now `float | None` with default `None`, these calls still work — `100` becomes the quantity. But the tests also need the `_env()` helper updated for the new `TICK_INTERVAL` default.

In `tests/test_guardrails.py`, update the `_env` helper:

```python
def _env(**overrides):
    base = {
        "API_BASE_URL": "http://localhost:8000/api",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "ACCOUNT_ID": "550e8400-e29b-41d4-a716-446655440000",
        "OLLAMA_MODEL": "mistral-nemo:latest",
        "WATCHLIST": "AAPL,MSFT",
        "TICK_INTERVAL": "120",
    }
    base.update(overrides)
    return base
```

- [ ] **Step 3: Run full test suite**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest -v`
Expected: all PASS

- [ ] **Step 4: Commit**

```bash
git add tests/test_integration.py tests/test_guardrails.py
git commit -m "test(agent): update integration and guardrails tests for poll/think and fractional trades"
```

---

### Task 12: Config Files + Final Cleanup

**Files:**
- Modify: `.env.example`
- Modify: `.env` (add new vars with defaults)
- Modify: `.gitignore`

- [ ] **Step 1: Update .env.example with complete config**

Rewrite `.env.example`:

```
# Connection
API_BASE_URL=http://localhost:8000/api
OLLAMA_BASE_URL=http://localhost:11434
ACCOUNT_ID=

# LLM
OLLAMA_MODEL=mistral-nemo:latest
OLLAMA_TEMPERATURE=0.3
OLLAMA_TIMEOUT=120

# Agent Behavior
TICK_INTERVAL=120
WATCHLIST=AAPL,MSFT,GOOGL,NVDA,AMZN
RECENT_TRADES_LIMIT=10
LOG_LEVEL=INFO

# Strategy
STRATEGY_FILE=strategy.md

# LLM Cooldown (seconds between LLM calls)
LLM_COOLDOWN=900

# Discovery (comma-separated symbols to scan; empty = disabled)
DISCOVERY_SYMBOLS=
DISCOVERY_INTERVAL=900
DISCOVERY_MIN_CHANGE=1.0

# Tick Logging
TRADES_LOG_FILE=trades_agent.log

# Guardrails (all optional, empty = disabled)
MAX_TRADE_VALUE=
MAX_TRADES_PER_DAY=
MAX_POSITION_PERCENT=
MIN_CASH_RESERVE_PERCENT=
TRADE_COOLDOWN_SECONDS=
```

- [ ] **Step 2: Update .env with new fields**

Add to the existing `.env` file (after the existing content):

```
# Strategy
STRATEGY_FILE=strategy.md

# LLM Cooldown
LLM_COOLDOWN=900

# Discovery
DISCOVERY_SYMBOLS=
DISCOVERY_INTERVAL=900
DISCOVERY_MIN_CHANGE=1.0

# Tick Logging
TRADES_LOG_FILE=trades_agent.log
```

- [ ] **Step 3: Update .gitignore**

Ensure `.gitignore` has:

```
.env
__pycache__/
*.pyc
.pytest_cache/
trades_agent.log
```

- [ ] **Step 4: Run final full test suite**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add .env.example .gitignore
git commit -m "chore(agent): update env example and gitignore for new config fields"
```

---

### Task 13: Smoke Test — End-to-End Manual Run

- [ ] **Step 1: Ensure backend is running**

Run: `cd /home/potato/claude/Fin-ap && docker compose up -d`

- [ ] **Step 2: Update .env with discovery symbols for testing**

Set `DISCOVERY_SYMBOLS=TSLA,META,NFLX,DIS,JPM` in `.env` to test discovery.

- [ ] **Step 3: Run the agent**

Run: `cd /home/potato/claude/Fin-ap/agent && python -m agent`

Observe:
- Strategy loads from `strategy.md`
- First poll fetches account, portfolio, watchlist quotes
- Discovery runs and finds candidates (if market is open / Finnhub returns data)
- LLM receives system + user prompt, returns reasoning + trades
- Trades execute (or are rejected by guardrails)
- `trades_agent.log` gets a JSONL entry

- [ ] **Step 4: Verify tick log**

Run: `cat trades_agent.log | python -m json.tool` (check last entry)
Expected: valid JSON with reasoning, proposals, executed, portfolio_snapshot fields

- [ ] **Step 5: Let loop run for at least one more poll cycle**

Watch logs for:
- Poll running at ~120s intervals
- LLM not firing until cooldown expires
- Discovery not firing until its cooldown expires
