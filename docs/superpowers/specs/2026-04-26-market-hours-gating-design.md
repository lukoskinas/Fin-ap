# Market Hours Gating & Temporal Context Design

**Date:** 2026-04-26  
**Status:** Approved

---

## Objective

Give the trading agent accurate awareness of market hours so it:
1. Skips LLM inference when the market is closed (no wasted compute, no stale-price trades)
2. Tells the LLM how many trading opportunities remain today, enabling deliberate portfolio-maximising decisions rather than aimless activity

A pre-market decision queue (LLM runs overnight and queues trades for market open) is a named future feature and is explicitly out of scope here.

---

## Approach

**Option B — Backend endpoint as shared source of truth.**

Market status is computed on the backend using `exchange_calendars` (NYSE calendar, no Finnhub API call) and served via `GET /api/market/status`. The result is cached in-process for 5 minutes. Any consumer — current agent, future agents, frontend — can call this single endpoint.

Rejected alternatives:
- Agent-only timezone math: blind to holidays, logic duplicated per consumer
- Finnhub `market_status()`: adds rate-limit pressure on the already-constrained free tier
- Hardcoded holiday list: requires manual annual maintenance

---

## Architecture

Six files change, one new file added per service:

| File | Change |
|---|---|
| `backend/app/market_status.py` | **New** — `exchange_calendars` logic + in-memory cache |
| `backend/app/routers/market.py` | **New** — `GET /api/market/status` endpoint |
| `backend/app/main.py` | Register market router |
| `agent/agent/api_client.py` | Add `get_market_status()` method |
| `agent/agent/loop.py` | Gate `think()` behind `is_open` check |
| `agent/agent/prompt_builder.py` | Add market context to `build_user_prompt()` |

### Data Flow

1. Agent `poll()` runs as normal (unchanged)
2. `loop.py` calls `api.get_market_status()` → `GET /api/market/status`
3. Backend computes status via `exchange_calendars`, returns cached result if fresh
4. **Market closed** → log "market closed, skipping think()" and advance tick counter
5. **Market open** → compute `remaining_opportunities`, call `think()` with enriched prompt

---

## Backend

### `backend/app/market_status.py`

Pure logic module with no FastAPI dependency. Single public function:

```python
def get_market_status() -> dict
```

Uses `exchange_calendars.get_calendar("XNYS")` for the NYSE calendar. Caches result in a module-level variable with a 5-minute TTL — plain Python, no Redis, no DB. Cache is process-local (correct for a single-process FastAPI app).

### `backend/app/routers/market.py`

```
GET /api/market/status
```

Response schema:

```json
{
  "is_open": true,
  "status": "OPEN",
  "next_open":  "2026-04-28T09:30:00-04:00",
  "next_close": "2026-04-28T16:00:00-04:00"
}
```

- `next_open` / `next_close` are always the *next* transition from now
- When open: `next_close` gives the agent its runway for today
- When closed: `next_open` gives the agent when trading resumes
- Both timestamps are ISO 8601 with timezone offset

### `backend/requirements.txt`

Add `exchange_calendars`.

---

## Agent

### `api_client.py`

New method:

```python
def get_market_status(self) -> dict:
    # GET /api/market/status
    # Returns backend response dict unchanged
    # Raises ApiError on non-200
```

### `loop.py`

After `poll()` succeeds, check market status before the LLM cooldown gate:

```python
try:
    market = trader.api.get_market_status()
except ApiError:
    market = {"is_open": True}  # fail-open
    logger.warning("[tick:%d] Market status check failed, assuming open", tick_number)

if not market["is_open"]:
    logger.info("[tick:%d] Market closed, skipping think()", tick_number)
    tick_number += 1
    continue
```

**Fail-open is intentional**: a broken status endpoint must not silently halt trading.

When market is open and the LLM cooldown has expired, `remaining_opportunities` is computed in `loop.py` before calling `think()`:

```python
from datetime import datetime, timezone
next_close = datetime.fromisoformat(market["next_close"])
remaining = max(0, int((next_close - datetime.now(timezone.utc)).total_seconds() // llm_cooldown))
```

`remaining_opportunities` is only computed and passed when `think()` is actually going to run (market open + cooldown expired). It is not computed on ticks where `think()` is skipped.

### `prompt_builder.py`

`build_user_prompt()` gains two optional parameters:

```python
def build_user_prompt(
    ...,
    market_status: str = "OPEN",
    remaining_opportunities: int | None = None,
)
```

Injected near the top of the user prompt as a `MARKET` section:

```
MARKET: OPEN | ~4 trading opportunities remaining today
MARKET: OPEN | Last trading opportunity today
MARKET: CLOSED
```

- When `remaining_opportunities == 1`: phrasing shifts to "Last trading opportunity today"
- When market is closed: just "MARKET: CLOSED" (think() is gated so this case only appears if fail-open triggers)
- When `remaining_opportunities is None`: omit the opportunities clause

---

## Error Handling

| Failure | Behavior |
|---|---|
| `exchange_calendars` raises in backend | 500 from `/api/market/status`; agent catches `ApiError`, fails open |
| Agent cannot reach backend | Same — fails open, logs WARNING |
| `remaining_opportunities` computes to 0 at close boundary | Prompt says "Last trading opportunity today" |
| Status endpoint is slow | Existing 10s `ApiClient` timeout covers this — no change needed |

---

## Testing

### Backend
- Unit tests mock `exchange_calendars` to return known open/closed/holiday states
- Assert response shape, correct `next_open`/`next_close` values, cache TTL behaviour (second call within TTL returns cached result without recomputing)

### Agent
- Mock `get_market_status()` returning open → assert `think()` is called
- Mock `get_market_status()` returning closed → assert `think()` is skipped
- Mock `get_market_status()` raising `ApiError` → assert `think()` is called (fail-open)
- Assert `remaining_opportunities` is passed correctly into `build_user_prompt()`

### Prompt builder
- Assert `MARKET` line renders correctly for: open with N opportunities, open with 1 opportunity ("Last"), closed

---

## Future Work

**Pre-market decision queue**: when the market is closed, the LLM runs and its trade proposals are persisted. On market open, queued proposals are executed first (with stale-price protection). Requires: persistent queue storage, price staleness validation, queue conflict resolution. Separate spec.
