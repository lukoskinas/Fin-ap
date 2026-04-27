# Position Limit Design

**Date:** 2026-04-26
**Status:** Approved

## Problem

The agent has accumulated 38 holdings, causing Finnhub rate limit errors on portfolio and dashboard page loads. A global cap of 10 positions per account will prevent this and keep API usage sustainable.

## Approach

Backend enforcement (hard limit) + agent prompt awareness (active wind-down).

## Backend Changes

### `backend/app/config.py`
Add `max_positions: int = 10` to `Settings`. Overridable via `MAX_POSITIONS` env var.

### `backend/app/routers/trades.py`
In the BUY branch, before creating a new `Holding`, count existing holdings for the account. Reject with HTTP 400 if already at the limit:

```
"Position limit reached. Maximum {n} positions allowed. Sell existing holdings to open new ones."
```

- Buying more of an **existing** holding is always allowed (no new position opened).
- Selling is always allowed.
- No DB migration required — pure application logic.

## Agent Changes

### `agent/agent/prompt_builder.py`

**`build_system_prompt(strategy_text, max_positions)`**
Add to the CONSTRAINTS section:
```
- You may hold at most {max_positions} positions. If you are at or over the limit, you MUST sell before opening any new positions.
```

**`build_user_prompt(..., max_positions, position_count)`**
Update the account summary line to include position count:
```
ACCOUNT: $12,345.00 cash | Portfolio value: $8,200.00 | Total P&L: +3.2% | Positions: 7/10
```
When over the limit:
```
Positions: 12/10 ⚠ OVER LIMIT — sell to reduce
```

### `docker-compose.yml` + `agent/.env.example`
Add `MAX_POSITIONS=10` to the agent service environment.

## Edge Cases

- **Accounts already over limit** (agent at 38): existing positions and buys into existing symbols are unaffected. Only new symbol buys are blocked. The agent will wind down naturally as it sells off positions.
- **Frontend**: the existing 400 error handling already surfaces the error message to the user. No frontend changes needed.
- **Human accounts**: same 10-position limit applies globally.

## Files Changed

| File | Change |
|------|--------|
| `backend/app/config.py` | Add `max_positions` setting |
| `backend/app/routers/trades.py` | Enforce limit on new `Holding` creation |
| `agent/agent/prompt_builder.py` | Pass `max_positions` + position count into prompts |
| `docker-compose.yml` | Add `MAX_POSITIONS=10` to agent env |
| `agent/.env.example` | Document `MAX_POSITIONS` |
