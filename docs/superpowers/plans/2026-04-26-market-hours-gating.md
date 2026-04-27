# Market Hours Gating & Temporal Context Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gate the agent's LLM inference on market hours and inject remaining trading opportunities into the prompt so the LLM makes deliberate, portfolio-maximising decisions.

**Architecture:** A new `GET /api/market/status` backend endpoint computes NYSE open/closed status via `exchange_calendars` (no Finnhub call) and caches the result in-process for 5 minutes. The agent calls this endpoint before each `think()` cycle: skips it when closed, injects remaining opportunities count when open. Both `loop.py` and `__main__.py` (first-tick path) gate through this check.

**Tech Stack:** `exchange_calendars` + `pandas` (backend only), Python `datetime`, FastAPI, pytest with `unittest.mock`

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `backend/app/market_status.py` | Create | NYSE calendar logic + 5-min in-memory cache |
| `backend/app/routers/market.py` | Create | `GET /api/market/status` thin router |
| `backend/app/main.py` | Modify | Register market router |
| `backend/pyproject.toml` | Modify | Add `exchange_calendars` dependency |
| `backend/tests/test_market_status.py` | Create | Unit tests for logic module |
| `backend/tests/test_market_router.py` | Create | Integration tests for HTTP endpoint |
| `agent/agent/api_client.py` | Modify | Add `get_market_status()` method |
| `agent/agent/prompt_builder.py` | Modify | Add `market_status` + `remaining_opportunities` to `build_user_prompt()` |
| `agent/agent/trader.py` | Modify | Thread `remaining_opportunities` through `think()` |
| `agent/agent/loop.py` | Modify | Gate `think()` on `is_open`; add `_remaining_opportunities()` helper |
| `agent/agent/__main__.py` | Modify | Gate first-tick `think()` on market status |
| `agent/tests/test_api_client.py` | Modify | Add `get_market_status` tests |
| `agent/tests/test_prompt_builder.py` | Modify | Add market context prompt tests |
| `agent/tests/test_loop_market_gate.py` | Create | Test loop gating logic |

---

## Task 1: Backend — market_status.py

**Files:**
- Create: `backend/app/market_status.py`
- Create: `backend/tests/test_market_status.py`
- Modify: `backend/pyproject.toml`

- [ ] **Step 1: Add exchange_calendars to pyproject.toml**

In `backend/pyproject.toml`, add `exchange_calendars` to the `dependencies` list:

```toml
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "sqlalchemy>=2.0.0",
    "psycopg2-binary>=2.9.0",
    "pydantic-settings>=2.0.0",
    "finnhub-python>=2.4.0",
    "exchange_calendars>=4.5",
]
```

- [ ] **Step 2: Write failing tests**

Create `backend/tests/test_market_status.py`:

```python
import time
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

import app.market_status as ms


@pytest.fixture(autouse=True)
def clear_cache():
    """Reset module-level cache before each test."""
    ms._cache = None
    ms._cache_time = 0.0
    yield
    ms._cache = None
    ms._cache_time = 0.0


def _make_calendar(is_open: bool, next_open_iso: str, next_close_iso: str):
    cal = MagicMock()
    cal.is_open_on_minute.return_value = is_open
    cal.next_open.return_value = pd.Timestamp(next_open_iso)
    cal.next_close.return_value = pd.Timestamp(next_close_iso)
    return cal


class TestGetMarketStatus:
    def test_returns_open_when_market_open(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            result = ms.get_market_status()

        assert result["is_open"] is True
        assert result["status"] == "OPEN"
        assert "16:00" in result["next_close"]
        assert "09:30" in result["next_open"]

    def test_returns_closed_when_market_closed(self):
        cal = _make_calendar(
            is_open=False,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-29 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            result = ms.get_market_status()

        assert result["is_open"] is False
        assert result["status"] == "CLOSED"

    def test_result_is_cached(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            ms.get_market_status()
            ms.get_market_status()

        # is_open_on_minute only called once — second call used cache
        assert cal.is_open_on_minute.call_count == 1

    def test_cache_expires_after_ttl(self):
        cal = _make_calendar(
            is_open=True,
            next_open_iso="2026-04-29 09:30:00-04:00",
            next_close_iso="2026-04-28 16:00:00-04:00",
        )
        with patch("app.market_status.xcals.get_calendar", return_value=cal):
            ms.get_market_status()
            ms._cache_time = time.monotonic() - ms._CACHE_TTL - 1  # expire cache
            ms.get_market_status()

        assert cal.is_open_on_minute.call_count == 2
```

- [ ] **Step 3: Run tests — confirm they fail**

```bash
cd /home/potato/claude/Fin-ap/backend
pip install -e ".[dev]"
pytest tests/test_market_status.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.market_status'`

- [ ] **Step 4: Implement market_status.py**

Create `backend/app/market_status.py`:

```python
import time

import exchange_calendars as xcals
import pandas as pd

_cache: dict | None = None
_cache_time: float = 0.0
_CACHE_TTL: float = 300.0  # 5 minutes


def get_market_status() -> dict:
    global _cache, _cache_time

    now = time.monotonic()
    if _cache is not None and (now - _cache_time) < _CACHE_TTL:
        return _cache

    cal = xcals.get_calendar("XNYS")
    ts = pd.Timestamp.now(tz="UTC")
    is_open = bool(cal.is_open_on_minute(ts))
    next_open = cal.next_open(ts).isoformat()
    next_close = cal.next_close(ts).isoformat()

    _cache = {
        "is_open": is_open,
        "status": "OPEN" if is_open else "CLOSED",
        "next_open": next_open,
        "next_close": next_close,
    }
    _cache_time = now
    return _cache
```

- [ ] **Step 5: Run tests — confirm they pass**

```bash
cd /home/potato/claude/Fin-ap/backend
pytest tests/test_market_status.py -v
```

Expected: 4 tests pass. Fix the cache test if `get_calendar` patching path needs adjustment — the patch target should match the import path used inside `market_status.py` (i.e., `app.market_status.xcals`).

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/app/market_status.py backend/tests/test_market_status.py
git commit -m "feat: add market_status module with NYSE calendar + 5-min cache"
```

---

## Task 2: Backend — market router + main.py

**Files:**
- Create: `backend/app/routers/market.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_market_router.py`

- [ ] **Step 1: Write failing endpoint test**

Create `backend/tests/test_market_router.py`:

```python
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    yield TestClient(app)


class TestMarketStatusEndpoint:
    def test_returns_open_status(self, client):
        mock_status = {
            "is_open": True,
            "status": "OPEN",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-28T16:00:00-04:00",
        }
        with patch("app.routers.market.get_market_status", return_value=mock_status):
            resp = client.get("/api/market/status")

        assert resp.status_code == 200
        data = resp.json()
        assert data["is_open"] is True
        assert data["status"] == "OPEN"
        assert "next_close" in data
        assert "next_open" in data

    def test_returns_closed_status(self, client):
        mock_status = {
            "is_open": False,
            "status": "CLOSED",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-29T16:00:00-04:00",
        }
        with patch("app.routers.market.get_market_status", return_value=mock_status):
            resp = client.get("/api/market/status")

        assert resp.status_code == 200
        assert resp.json()["is_open"] is False
        assert resp.json()["status"] == "CLOSED"
```

- [ ] **Step 2: Run test — confirm it fails**

```bash
cd /home/potato/claude/Fin-ap/backend
pytest tests/test_market_router.py -v
```

Expected: `404 Not Found` (route not registered yet).

- [ ] **Step 3: Create the router**

Create `backend/app/routers/market.py`:

```python
from fastapi import APIRouter

from app.market_status import get_market_status as _get_status

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/status")
def market_status():
    return _get_status()
```

- [ ] **Step 4: Register router in main.py**

In `backend/app/main.py`, add the import and `include_router` call:

```python
from app.routers import accounts, portfolio, stocks, trades, market  # add market

# ... existing code ...

app.include_router(accounts.router)
app.include_router(stocks.router)
app.include_router(trades.router)
app.include_router(portfolio.router)
app.include_router(market.router)   # add this line
```

- [ ] **Step 5: Run tests — confirm they pass**

```bash
cd /home/potato/claude/Fin-ap/backend
pytest tests/test_market_router.py -v
```

Expected: 2 tests pass.

- [ ] **Step 6: Run full backend test suite**

```bash
cd /home/potato/claude/Fin-ap/backend
pytest -v
```

Expected: all tests pass (no regressions).

- [ ] **Step 7: Commit**

```bash
git add backend/app/routers/market.py backend/app/main.py backend/tests/test_market_router.py
git commit -m "feat: add GET /api/market/status endpoint"
```

---

## Task 3: Agent — prompt_builder.py market context

**Files:**
- Modify: `agent/agent/prompt_builder.py`
- Modify: `agent/tests/test_prompt_builder.py`

- [ ] **Step 1: Write failing tests**

Add the following class to `agent/tests/test_prompt_builder.py`:

```python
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
```

- [ ] **Step 2: Run tests — confirm they fail**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_prompt_builder.py::TestBuildUserPromptMarketContext -v
```

Expected: `TypeError` — `build_user_prompt()` doesn't accept `market_status` or `remaining_opportunities`.

- [ ] **Step 3: Implement in prompt_builder.py**

Update `build_user_prompt()` signature and add the MARKET section. The full updated function (only the signature and top of the function changes — all existing logic is preserved):

```python
def build_user_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
    discovery: list[dict] | None = None,
    max_positions: int = 10,
    market_status: str | None = None,
    remaining_opportunities: int | None = None,
) -> str:
    total_value = summary.get("portfolio_value", 0) + summary["balance"]
    position_count = len(holdings)
    if position_count >= max_positions:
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

    # Market context
    if market_status is not None:
        if market_status == "OPEN" and remaining_opportunities is not None:
            if remaining_opportunities == 1:
                market_line = "MARKET: OPEN | Last trading opportunity today"
            else:
                market_line = f"MARKET: OPEN | ~{remaining_opportunities} trading opportunities remaining today"
        else:
            market_line = f"MARKET: {market_status}"
        lines.append(market_line)
        lines.append("")

    # Holdings  (rest of function unchanged from here)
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

- [ ] **Step 4: Run all prompt_builder tests**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_prompt_builder.py -v
```

Expected: all tests pass (new + existing).

- [ ] **Step 5: Commit**

```bash
git add agent/agent/prompt_builder.py agent/tests/test_prompt_builder.py
git commit -m "feat: add market_status and remaining_opportunities to user prompt"
```

---

## Task 4: Agent — trader.py think() signature

**Files:**
- Modify: `agent/agent/trader.py`
- Modify: `agent/tests/test_trader.py`

- [ ] **Step 1: Write failing test**

Add to the `TestThink` class in `agent/tests/test_trader.py`:

```python
def test_think_passes_market_context_to_prompt(self):
    api = _mock_api()
    llm = _mock_llm({"trades": [], "reasoning": "holding"})
    cfg = _mock_config()
    discovery = MagicMock()
    discovery.maybe_run.return_value = None

    with patch("agent.trader.build_user_prompt") as mock_build:
        mock_build.return_value = "MARKET: OPEN | ~3 trading opportunities remaining today\n..."
        trader = Trader(api, llm, cfg, strategy_text="test", discovery=discovery)
        trader.poll()
        trader.think(remaining_opportunities=3)

    _, kwargs = mock_build.call_args
    assert kwargs.get("remaining_opportunities") == 3
    assert kwargs.get("market_status") == "OPEN"
```

- [ ] **Step 2: Run test — confirm it fails**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_trader.py::TestThink::test_think_passes_market_context_to_prompt -v
```

Expected: `TypeError` — `think()` doesn't accept `remaining_opportunities`.

- [ ] **Step 3: Update think() in trader.py**

Change the `think()` signature (line 78) and the `build_user_prompt` call inside it:

```python
def think(self, remaining_opportunities: int | None = None) -> dict:
    """Slow cycle: build prompt, call LLM, validate, execute trades."""
    if not self._polled:
        raise RuntimeError("Must call poll() before think()")

    # Build prompt
    system_prompt = build_system_prompt(self._strategy_text, max_positions=self._config.max_positions)
    user_prompt = build_user_prompt(
        self._summary,
        self._holdings,
        self._watchlist_quotes,
        self._recent_trades,
        discovery=self._discovery_candidates,
        max_positions=self._config.max_positions,
        market_status="OPEN",
        remaining_opportunities=remaining_opportunities,
    )
    # ... rest of the method is unchanged
```

Only change the signature line and the `build_user_prompt` call. Everything else in `think()` stays identical.

- [ ] **Step 4: Run all trader tests**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_trader.py -v
```

Expected: all tests pass (existing tests still work because `remaining_opportunities` defaults to `None`).

- [ ] **Step 5: Commit**

```bash
git add agent/agent/trader.py agent/tests/test_trader.py
git commit -m "feat: thread remaining_opportunities through trader.think()"
```

---

## Task 5: Agent — api_client.py get_market_status

**Files:**
- Modify: `agent/agent/api_client.py`
- Modify: `agent/tests/test_api_client.py`

- [ ] **Step 1: Write failing test**

Add to `agent/tests/test_api_client.py`:

```python
class TestGetMarketStatus:
    def test_returns_open_status(self):
        status = {
            "is_open": True,
            "status": "OPEN",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-28T16:00:00-04:00",
        }
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(200, status)) as mock:
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_market_status()

        assert result["is_open"] is True
        assert result["status"] == "OPEN"
        assert "next_close" in result
        mock.assert_called_once_with(f"{BASE_URL}/market/status", timeout=10)

    def test_returns_closed_status(self):
        status = {
            "is_open": False,
            "status": "CLOSED",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-29T16:00:00-04:00",
        }
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(200, status)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            result = client.get_market_status()

        assert result["is_open"] is False

    def test_raises_api_error_on_failure(self):
        with patch("agent.api_client.requests.get",
                   return_value=_mock_response(503)):
            client = ApiClient(BASE_URL, ACCOUNT_ID)
            with pytest.raises(ApiError):
                client.get_market_status()
```

- [ ] **Step 2: Run test — confirm it fails**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_api_client.py::TestGetMarketStatus -v
```

Expected: `AttributeError` — `ApiClient` has no `get_market_status`.

- [ ] **Step 3: Add method to api_client.py**

Add after `get_recent_trades()` in `agent/agent/api_client.py`:

```python
def get_market_status(self) -> dict:
    resp = requests.get(
        f"{self._base_url}/market/status",
        timeout=self._timeout,
    )
    if resp.status_code != 200:
        raise ApiError(f"Failed to get market status: {resp.text}", resp.status_code)
    return resp.json()
```

- [ ] **Step 4: Run all api_client tests**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_api_client.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add agent/agent/api_client.py agent/tests/test_api_client.py
git commit -m "feat: add get_market_status() to ApiClient"
```

---

## Task 6: Agent — loop.py + \_\_main\_\_.py market gate

**Files:**
- Modify: `agent/agent/loop.py`
- Modify: `agent/agent/__main__.py`
- Create: `agent/tests/test_loop_market_gate.py`

- [ ] **Step 1: Write failing tests**

Create `agent/tests/test_loop_market_gate.py`:

```python
from unittest.mock import MagicMock, call, patch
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
                run_loop(trader, tick_interval=1, llm_cooldown=1)

        trader.think.assert_called_once()

    def test_think_skipped_when_market_closed(self):
        trader = self._make_trader(market_open=False)

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1)

        trader.think.assert_not_called()

    def test_think_called_when_status_check_fails(self):
        """Fail-open: ApiError on status check must not block think()."""
        trader = self._make_trader(market_open=True)
        trader._api.get_market_status.side_effect = ApiError("connection refused")

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1)

        trader.think.assert_called_once()

    def test_remaining_opportunities_passed_to_think(self):
        trader = self._make_trader(market_open=True, next_close_offset_hours=1)
        # 1h / 30min cooldown = 2 opportunities

        with patch("agent.loop.time.sleep", side_effect=[None, StopIteration]):
            with pytest.raises(StopIteration):
                run_loop(trader, tick_interval=1, llm_cooldown=1800)

        call_kwargs = trader.think.call_args
        assert call_kwargs.kwargs.get("remaining_opportunities") == 2
```

- [ ] **Step 2: Run tests — confirm they fail**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_loop_market_gate.py -v
```

Expected: `ImportError` — `_remaining_opportunities` not yet defined in `loop.py`.

- [ ] **Step 3: Update loop.py**

Replace the entire contents of `agent/agent/loop.py` with:

```python
import logging
import time
from datetime import datetime, timezone

from agent.api_client import ApiError
from agent.trader import Trader

logger = logging.getLogger(__name__)


def _remaining_opportunities(next_close_iso: str | None, llm_cooldown: int) -> int | None:
    if not next_close_iso:
        return None
    next_close = datetime.fromisoformat(next_close_iso)
    return max(0, int((next_close - datetime.now(timezone.utc)).total_seconds() // llm_cooldown))


def run_loop(trader: Trader, tick_interval: int, llm_cooldown: int):
    """Run the agent loop. poll() runs every tick, think() runs on LLM cooldown when market is open."""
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

        # Market status gate
        try:
            market = trader._api.get_market_status()
        except ApiError:
            logger.warning("[tick:%d] Market status check failed, assuming open", tick_number)
            market = {"is_open": True, "next_close": None}

        if not market["is_open"]:
            logger.info("[tick:%d] Market closed, skipping think()", tick_number)
            tick_number += 1
            continue

        now = time.monotonic()
        if now - last_think_time >= llm_cooldown:
            remaining = _remaining_opportunities(market.get("next_close"), llm_cooldown)
            logger.info("[tick:%d] LLM cooldown expired, running think() (~%s opportunities left)",
                        tick_number, remaining if remaining is not None else "?")
            try:
                result = trader.think(remaining_opportunities=remaining)
                logger.info("[tick:%d] Think: %d proposed, %d executed, %d failed",
                            tick_number, result["proposed"], result["executed"], result["failed"])
            except Exception:
                logger.exception("[tick:%d] Think failed", tick_number)
            last_think_time = time.monotonic()
        else:
            remaining_cooldown = llm_cooldown - (now - last_think_time)
            logger.info("[tick:%d] LLM cooldown: %.0fs remaining", tick_number, remaining_cooldown)

        tick_number += 1
```

- [ ] **Step 4: Update \_\_main\_\_.py first-tick path**

In `agent/agent/__main__.py`, replace the first-tick block (step 7, lines 87–95) with:

```python
    # 7. Create trader and run first tick immediately
    trader = Trader(api, llm, config, strategy_text=strategy_text, discovery=discovery)
    logger.info("Running first tick (poll + think)...")
    try:
        trader.poll()

        try:
            market = api.get_market_status()
        except ApiError:
            logger.warning("Market status check failed on first tick, assuming open")
            market = {"is_open": True, "next_close": None}

        if market["is_open"]:
            from agent.loop import _remaining_opportunities
            remaining = _remaining_opportunities(market.get("next_close"), config.llm_cooldown)
            result = trader.think(remaining_opportunities=remaining)
            logger.info("First tick: %d proposed, %d executed, %d failed",
                        result["proposed"], result["executed"], result["failed"])
        else:
            logger.info("Market closed on first tick, skipping think()")
    except Exception:
        logger.exception("First tick failed, entering loop anyway")
```

- [ ] **Step 5: Run all loop tests**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest tests/test_loop_market_gate.py -v
```

Expected: all tests pass.

- [ ] **Step 6: Run full agent test suite**

```bash
cd /home/potato/claude/Fin-ap/agent
pytest -v
```

Expected: all tests pass (no regressions). If any existing tests in `test_trader.py` fail due to the `think()` signature change, they need no fix — `remaining_opportunities=None` is the default and existing calls without the argument are backward-compatible.

- [ ] **Step 7: Commit**

```bash
git add agent/agent/loop.py agent/agent/__main__.py agent/tests/test_loop_market_gate.py
git commit -m "feat: gate think() on market hours, inject remaining opportunities into prompt"
```

---

## Task 7: Rebuild Docker images and smoke test

**Files:** none

- [ ] **Step 1: Rebuild and restart services**

```bash
cd /home/potato/claude/Fin-ap
docker compose up -d --build backend agent
```

- [ ] **Step 2: Verify the market status endpoint is live**

```bash
curl -s http://localhost:8000/api/market/status | python3 -m json.tool
```

Expected output (shape):
```json
{
    "is_open": false,
    "status": "CLOSED",
    "next_open": "2026-04-28T09:30:00-04:00",
    "next_close": "2026-04-28T16:00:00-04:00"
}
```

- [ ] **Step 3: Verify agent logs show market gate**

```bash
docker compose logs --tail=30 agent
```

Expected to see one of:
- `Market closed on first tick, skipping think()`
- `First tick: N proposed, N executed, N failed` (if market open)
- `[tick:2] Market closed, skipping think()`

- [ ] **Step 4: Commit**

No code changes — if services are healthy this is the final verification step. No commit needed.

---

## Future Work (out of scope)

**Pre-market decision queue**: when market is closed, run `think()` and persist proposals to a queue file. On market open, execute queued proposals first (with stale-price validation). Requires a separate spec.
