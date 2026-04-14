# Agent Improvements: Smarter Decisions, Discovery & Autonomy

**Date:** 2026-04-14
**Status:** Approved

## Overview

Improve the LLM trading agent from a basic stateless ticker into a smarter, more autonomous system. Three pillars: configurable trading persona, Finnhub-powered stock discovery, and a decoupled poll/think loop that separates data fetching from LLM reasoning.

## Goals

- Let the user define a trading strategy in plain text that the LLM follows
- Give the LLM richer context per decision (holdings duration, discovery candidates, recent trade history)
- Autonomously discover trading opportunities via Finnhub data, filtered programmatically before the LLM sees them
- Decouple fast data polling from slower LLM calls so the agent stays aware of the market between decisions
- Log every LLM decision with reasoning to `trades_agent.log` for review and future trade journal support

## Non-Goals

- Full trade journal with historical analysis (follow-up)
- LLM-initiated discovery (the LLM evaluates candidates, it doesn't request them)
- Multi-model or multi-account support
- New backend API endpoints (uses existing Finnhub/backend APIs only)

---

## 1. Configurable Trading Persona

### `strategy.md`

A plain-text file in the `agent/` directory (next to `.env`). Read once at startup and injected as the system-level framing in every LLM prompt.

Example content:

```markdown
You are a momentum-oriented swing trader. You look for stocks with strong
recent price movement and ride trends for days to weeks.

Entry rules:
- Buy stocks showing >2% daily gains with conviction
- Prefer adding to winning positions over opening new ones

Exit rules:
- Sell positions that drop 5% below your average cost
- Take profits at 15%+ gains

Risk management:
- Never put more than 25% of the portfolio in one stock
- Keep at least 30% cash
```

If the file is missing or empty, the agent falls back to a generic balanced-trader default baked into the prompt builder.

### Config

- `STRATEGY_FILE` env var (default: `strategy.md`, relative to agent working directory)

---

## 2. Richer Prompt Structure

### Current State

Single user message, flat text dump with raw numbers. No system message.

### New Structure

**System message** (stable across ticks):
- Full contents of `strategy.md`
- JSON output format rules
- Constraints: only trade symbols presented, provide brief reasoning

**User message** (changes each tick):
- Account summary: cash, total portfolio value, overall P/L
- Current holdings with enriched data:
  - Shares, avg cost, current price
  - P/L in dollars and percent
  - Approximate holding duration (derived from earliest open trade for that symbol)
- Watchlist quotes with daily percent change
- Discovery candidates (only on ticks where discovery ran — see Section 3)
- Recent trades (last N from backend)

### LLM Output Format

```json
{
  "reasoning": "NVDA up 3% today, aligns with momentum strategy. Taking partial profits on AAPL after 12% gain.",
  "trades": [
    {"side": "BUY", "symbol": "NVDA", "amount": 500},
    {"side": "SELL", "symbol": "AAPL", "quantity": 2.5}
  ]
}
```

Each trade specifies **either** `quantity` (fractional shares, e.g. 2.5) **or** `amount` (dollar amount, e.g. 500). The backend resolves dollar amounts into fractional shares automatically. This is especially useful for buys — the LLM can think in dollar terms ("invest $500 in NVDA") without needing to calculate share counts from prices. For sells, `quantity` is more natural ("sell 2.5 shares of AAPL").

The `reasoning` field is optional — if the LLM omits it, the agent logs an empty string. It is not used for trade decisions. It serves debugging now and becomes the data source for the future trade journal.

### Ollama Client Changes

Switch from single `user` message to `system` + `user` messages. The `chat()` method accepts both. mistral-nemo supports this pattern.

---

## 3. Finnhub Discovery Pipeline

### Concept

The agent code (not the LLM) periodically scans a broader pool of symbols, applies numeric filters, and presents interesting candidates to the LLM for evaluation.

### Flow

1. **Scan list** — configured via `DISCOVERY_SYMBOLS` env var. A larger pool than the watchlist (e.g. 30-50 symbols covering major sectors). The watchlist symbols are excluded from discovery since they're already tracked.

2. **Fetch data** — for each discovery symbol, call the backend's existing endpoints:
   - `GET /api/stocks/{symbol}/quote` — price, daily percent change
   - `GET /api/stocks/{symbol}/profile` — sector, market cap, company name

3. **Numeric filter** — only surface candidates where something notable is happening. Default filter: absolute daily change > 1%. Configurable via `DISCOVERY_MIN_CHANGE` (default: 1.0).

4. **Present to LLM** — filtered candidates appear in the user message as a "Discovery" section with price, daily change, sector, and market cap. The LLM decides whether to trade any of them, same as watchlist stocks.

5. **No stale data** — discovery candidates are only included in the prompt on ticks where discovery actually ran. On non-discovery ticks, the section is omitted entirely.

### Cooldown

Discovery runs at most once every `DISCOVERY_INTERVAL` seconds (default: 900 / 15 minutes). A simple timestamp comparison: if `now - last_discovery_time < interval`, skip. This is independent of the tick interval.

### Rate Limiting

With 30-50 discovery symbols, each requiring a quote + profile call, a single discovery run could make ~100 API calls. The backend's Finnhub client already has TTL-based price caching (`PriceCache` model), which helps. Discovery calls are made sequentially with no added delay — the backend cache handles rate limiting toward Finnhub.

### Config

- `DISCOVERY_SYMBOLS` — comma-separated broader scan list (default: empty, discovery disabled)
- `DISCOVERY_INTERVAL` — seconds between discovery runs (default: 900)
- `DISCOVERY_MIN_CHANGE` — minimum absolute daily percent change to surface a candidate (default: 1.0)

---

## 4. Decoupled Poll/Think Loop

### Current State

Single `tick()` method does everything: fetch data, call LLM, execute trades. Runs on `TICK_INTERVAL` (currently 1800s).

### New Model

Two phases, different cadences:

**`poll()`** — runs every tick (fast cycle, default 120s):
- Fetch account summary, portfolio, watchlist quotes
- Run discovery if cooldown has expired
- Store fetched data on the Trader instance

**`think()`** — runs only when LLM cooldown has expired (default 900s):
- Build prompt from latest polled data
- Call LLM
- Parse response, run guardrails, execute trades
- Log results to `trades_agent.log`

The loop calls `poll()` every tick. It calls `think()` only when `now - last_llm_call >= llm_cooldown`. On the first tick, both run immediately.

### Config

- `TICK_INTERVAL` — poll cycle (default: 120s, reduced from 1800s)
- `LLM_COOLDOWN` — minimum seconds between LLM calls (default: 900)

---

## 5. Tick Logging (`trades_agent.log`)

### Format

JSONL — one JSON object per line, appended each time `think()` runs.

### Schema

```json
{
  "timestamp": "2026-04-14T15:30:00Z",
  "reasoning": "NVDA momentum strong, buying $500 worth. Taking partial profits on AAPL.",
  "proposals": [
    {"side": "BUY", "symbol": "NVDA", "amount": 500},
    {"side": "SELL", "symbol": "AAPL", "quantity": 2.5}
  ],
  "executed": [
    {"side": "BUY", "symbol": "NVDA", "amount": 500, "price": 142.50, "quantity_filled": 3.50}
  ],
  "rejected": [
    {"side": "SELL", "symbol": "AAPL", "quantity": 2.5, "reason": "Cooldown: last AAPL trade was 120s ago"}
  ],
  "failed": [],
  "portfolio_snapshot": {
    "cash": 45000.00,
    "total_value": 98500.00,
    "total_pnl_percent": 3.2
  }
}
```

### Config

- `TRADES_LOG_FILE` — path to log file (default: `trades_agent.log`, relative to agent working directory)

---

## 6. File Changes

### Modified

| File | Changes |
|------|---------|
| `config.py` | Add: `strategy_file`, `discovery_symbols`, `discovery_interval`, `discovery_min_change`, `llm_cooldown`, `trades_log_file`. Change `TICK_INTERVAL` default to 120. |
| `ollama_client.py` | Accept `system` + `user` messages instead of single prompt string. |
| `prompt_builder.py` | Rewrite: separate system/user content, add discovery section, richer holdings context, strategy injection. |
| `trader.py` | Split `tick()` into `poll()` and `think()`. Add discovery cooldown tracking, tick logging, reasoning extraction. |
| `api_client.py` | Add `get_profile(symbol)` method. Update `place_trade()` to accept fractional `quantity` (Decimal/float) or `amount` (dollar amount), passing exactly one to the backend. |
| `parser.py` | Extract `reasoning` field from LLM response. Parse trades with either `quantity` (fractional float) or `amount` (dollar float). `TradeProposal` gains optional `quantity: float | None` and `amount: float | None` fields (exactly one set). |
| `loop.py` | Call `poll()` every tick, `think()` only on LLM cooldown. |
| `__main__.py` | Load strategy file at startup, pass to trader. |

### New

| File | Purpose |
|------|---------|
| `strategy.md` | Default trading persona, user-editable. |
| `discovery.py` | Fetch scan list quotes/profiles, apply numeric filters, return candidates. |
| `tick_log.py` | Append JSONL entries to `trades_agent.log`. |

### Unchanged

| File | Reason |
|------|--------|
| `guardrails.py` | Works as-is, no changes needed. |

---

## 7. Config Summary

| Variable | Default | Description |
|----------|---------|-------------|
| `STRATEGY_FILE` | `strategy.md` | Path to trading persona file |
| `TICK_INTERVAL` | `120` | Seconds between poll cycles |
| `LLM_COOLDOWN` | `900` | Minimum seconds between LLM calls |
| `DISCOVERY_SYMBOLS` | *(empty)* | Comma-separated broader scan list; empty disables discovery |
| `DISCOVERY_INTERVAL` | `900` | Seconds between discovery scans |
| `DISCOVERY_MIN_CHANGE` | `1.0` | Minimum absolute daily % change to surface a candidate |
| `TRADES_LOG_FILE` | `trades_agent.log` | Path to JSONL tick log |

All existing config variables (`API_BASE_URL`, `OLLAMA_*`, `ACCOUNT_ID`, `WATCHLIST`, `RECENT_TRADES_LIMIT`, `LOG_LEVEL`, guardrails) remain unchanged.
