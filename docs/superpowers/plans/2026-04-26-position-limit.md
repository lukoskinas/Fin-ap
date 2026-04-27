# Position Limit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cap every account at a configurable maximum number of open positions (default 10), enforced at the backend and communicated to the agent via its prompt.

**Architecture:** Backend config gets a `max_positions` setting; the BUY path in `trades.py` rejects new-symbol buys when the account is already at the cap; the agent's `config.py`, `prompt_builder.py`, and `trader.py` are updated so the LLM sees its current position count vs. the limit and is instructed to sell before opening new ones.

**Tech Stack:** FastAPI/SQLAlchemy (backend), Python dataclass config + prompt string-building (agent), pytest

---

### Task 1: Backend — add `max_positions` to config and enforce in trade router

**Files:**
- Modify: `backend/app/config.py`
- Modify: `backend/app/routers/trades.py`
- Test: `backend/tests/test_trades.py`

- [ ] **Step 1: Write the failing tests**

Add to the bottom of `backend/tests/test_trades.py`:

```python
def test_position_limit_blocks_new_symbol(client):
    """Buying into a new symbol when at the limit returns 400."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        resp = client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })
        assert resp.status_code == 201, f"Expected 201 for {sym}, got {resp.status_code}: {resp.json()}"

    # 11th distinct symbol should be rejected
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "ZZZ", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 400
    assert "position limit" in resp.json()["detail"].lower()


def test_position_limit_allows_existing_symbol(client):
    """Buying more of an already-held symbol is always allowed, even at the limit."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })

    # Buying more of an existing holding must succeed
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 201


def test_position_limit_allows_sell_when_at_limit(client):
    """Selling is always allowed regardless of position count."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })

    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 1,
    })
    assert resp.status_code == 201
```

Note: the mock Finnhub client in `conftest.py` returns a fixed price for AAPL and MSFT. The symbols AAA–ZZZ will return `None` (unknown symbol) unless supported. Check `conftest.py` to see how `MockFinnhubClient` works — you may need to make it return a default price for any unknown symbol so the limit tests can open 10 positions.

- [ ] **Step 2: Check and patch the mock Finnhub client**

Read `backend/tests/conftest.py`. If `MockFinnhubClient.get_price` returns `None` for unknown symbols, change it to return `Decimal("100.00")` for any symbol not in its lookup table. This lets the test open 10 positions across arbitrary tickers.

Example pattern in conftest:
```python
MOCK_PRICES = {
    "AAPL": Decimal("182.50"),
    "MSFT": Decimal("416.40"),
}

class MockFinnhubClient:
    def get_price(self, symbol, db):
        return MOCK_PRICES.get(symbol, Decimal("100.00"))  # default for any symbol

    def get_quote(self, symbol, db):
        price = self.get_price(symbol, db)
        return {"symbol": symbol, "price": price, "change": Decimal("0"),
                "percent_change": Decimal("0"), "high": price, "low": price,
                "open": price, "previous_close": price, "timestamp": 0}
```

- [ ] **Step 3: Run the tests to verify they fail**

```bash
cd backend && pytest tests/test_trades.py::test_position_limit_blocks_new_symbol tests/test_trades.py::test_position_limit_allows_existing_symbol tests/test_trades.py::test_position_limit_allows_sell_when_at_limit -v
```

Expected: FAIL (enforcement not yet implemented)

- [ ] **Step 4: Add `max_positions` to `backend/app/config.py`**

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://finap:finap@localhost:5432/finap"
    finnhub_api_key: str = ""
    price_cache_ttl_seconds: int = 300
    cors_origins: str = "http://localhost:3000,http://localhost:3001"
    max_positions: int = 10

    model_config = {"env_file": ".env"}


settings = Settings()
```

- [ ] **Step 5: Enforce the limit in `backend/app/routers/trades.py`**

Import `settings` at the top and add the check inside the `BUY` branch, before the `else` that creates a new `Holding`. The full updated BUY block (lines 50–76) becomes:

```python
    if side == TradeSide.BUY:
        if account.balance < total_cost:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient balance. Current balance: {account.balance}",
            )
        account.balance -= total_cost

        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if holding:
            total_shares = holding.quantity + quantity
            holding.avg_cost_basis = (
                (holding.avg_cost_basis * holding.quantity) + (price * quantity)
            ) / total_shares
            holding.quantity = total_shares
        else:
            position_count = (
                db.query(Holding)
                .filter(Holding.account_id == account.id)
                .count()
            )
            if position_count >= settings.max_positions:
                raise HTTPException(
                    status_code=400,
                    detail=f"Position limit reached. Maximum {settings.max_positions} positions allowed. Sell existing holdings to open new ones.",
                )
            holding = Holding(
                account_id=account.id,
                symbol=symbol,
                quantity=quantity,
                avg_cost_basis=price,
            )
            db.add(holding)
```

Also add the import at the top of trades.py:
```python
from app.config import settings
```

- [ ] **Step 6: Run the tests and verify they pass**

```bash
cd backend && pytest tests/test_trades.py -v
```

Expected: all tests PASS including the three new ones.

- [ ] **Step 7: Commit**

```bash
git add backend/app/config.py backend/app/routers/trades.py backend/tests/test_trades.py backend/tests/conftest.py
git commit -m "feat: enforce max_positions limit on new holdings"
```

---

### Task 2: Agent — add `max_positions` to config, prompt builder, and trader

**Files:**
- Modify: `agent/agent/config.py`
- Modify: `agent/agent/prompt_builder.py`
- Modify: `agent/agent/trader.py`
- Modify: `agent/.env.example`
- Modify: `docker-compose.yml`
- Test: `agent/tests/test_config.py`
- Test: `agent/tests/test_prompt_builder.py`

- [ ] **Step 1: Write the failing tests**

Add to `agent/tests/test_config.py` (inside the `TestConfig` class, after existing tests):

```python
    def test_max_positions_defaults_to_10(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.max_positions == 10

    def test_max_positions_reads_from_env(self):
        with patch.dict(os.environ, _env(MAX_POSITIONS="5"), clear=False):
            cfg = load_config()
            assert cfg.max_positions == 5
```

Add to `agent/tests/test_prompt_builder.py` (inside `TestBuildSystemPrompt`):

```python
    def test_contains_position_limit_constraint(self):
        prompt = build_system_prompt(STRATEGY_TEXT, max_positions=10)
        assert "10 positions" in prompt or "10" in prompt
        assert "sell" in prompt.lower()
```

Add to `agent/tests/test_prompt_builder.py` (inside `TestBuildUserPrompt`):

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd agent && pytest tests/test_config.py tests/test_prompt_builder.py -v
```

Expected: FAIL on the four new tests.

- [ ] **Step 3: Add `max_positions` to `agent/agent/config.py`**

Add the field to the `Config` dataclass (after `trade_cooldown_seconds`):

```python
    # Position limit
    max_positions: int
```

Add the loader line inside `load_config()` (after `trade_cooldown_seconds`):

```python
        max_positions=int(os.environ.get("MAX_POSITIONS", "10")),
```

- [ ] **Step 4: Update `agent/agent/prompt_builder.py`**

Change `build_system_prompt` to accept `max_positions` and inject a constraint:

```python
def build_system_prompt(strategy_text: str, max_positions: int = 10) -> str:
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
        f"- You may hold at most {max_positions} positions. If you are at or over the limit, you MUST sell before opening any new positions.",
    ]
    return "\n".join(lines)
```

Change `build_user_prompt` to accept `max_positions` and `position_count` (derived from `len(holdings)`) and inject them into the account summary line:

```python
def build_user_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
    discovery: list[dict] | None = None,
    max_positions: int = 10,
) -> str:
    total_value = summary.get("portfolio_value", 0) + summary["balance"]
    position_count = len(holdings)

    if position_count > max_positions:
        positions_str = f"Positions: {position_count}/{max_positions} ⚠ OVER LIMIT — sell to reduce"
    else:
        positions_str = f"Positions: {position_count}/{max_positions}"

    lines = [
        f"ACCOUNT: {_fmt_currency(summary['balance'])} cash"
        f" | Portfolio value: {_fmt_currency(total_value)}"
        f" | Total P&L: {_fmt_percent(summary['total_pnl_percent'])}"
        f" | {positions_str}",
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

- [ ] **Step 5: Update `agent/agent/trader.py` call sites**

In `think()`, pass `max_positions` to both prompt builder calls:

```python
        system_prompt = build_system_prompt(self._strategy_text, max_positions=self._config.max_positions)
        user_prompt = build_user_prompt(
            self._summary,
            self._holdings,
            self._watchlist_quotes,
            self._recent_trades,
            discovery=self._discovery_candidates,
            max_positions=self._config.max_positions,
        )
```

- [ ] **Step 6: Run the agent tests**

```bash
cd agent && pytest tests/test_config.py tests/test_prompt_builder.py -v
```

Expected: all tests PASS.

- [ ] **Step 7: Update `agent/.env.example`**

Add under the `# Agent Behavior` section:

```
# Maximum number of open positions allowed (matches backend MAX_POSITIONS)
MAX_POSITIONS=10
```

- [ ] **Step 8: Update `docker-compose.yml`**

Add `MAX_POSITIONS: "10"` to the agent service `environment` block, after `DISCOVERY_MAX_CANDIDATES`:

```yaml
      DISCOVERY_MAX_CANDIDATES: "10"
      MAX_POSITIONS: "10"
```

- [ ] **Step 9: Run the full agent test suite**

```bash
cd agent && pytest -v
```

Expected: all tests PASS.

- [ ] **Step 10: Commit**

```bash
git add agent/agent/config.py agent/agent/prompt_builder.py agent/agent/trader.py \
        agent/.env.example docker-compose.yml \
        agent/tests/test_config.py agent/tests/test_prompt_builder.py
git commit -m "feat: surface position limit in agent prompt"
```

---

### Task 3: Rebuild and verify

- [ ] **Step 1: Rebuild Docker services**

```bash
docker compose up -d --build backend agent
```

- [ ] **Step 2: Verify agent logs show position count**

```bash
docker compose logs -f agent
```

Look for the account summary line in the LLM prompt (logged at DEBUG level if `LOG_LEVEL=DEBUG`) showing `Positions: 38/10 ⚠ OVER LIMIT — sell to reduce`. The agent should begin proposing sells on its next tick.

- [ ] **Step 3: Verify backend rejects new positions**

```bash
# Find any non-held symbol and try to buy it for the agent account (currently at 38 positions)
curl -s -X POST http://localhost:8000/api/trades \
  -H "Content-Type: application/json" \
  -d '{"account_id":"639874ad-8433-434d-b5bb-ddd8d0a55945","symbol":"ZZZZ","side":"BUY","quantity":1}' \
  | python3 -m json.tool
```

Expected response:
```json
{
  "detail": "Position limit reached. Maximum 10 positions allowed. Sell existing holdings to open new ones."
}
```

- [ ] **Step 4: Commit**

No code changes in this task — commit is only needed if you had to tweak anything during verification.
