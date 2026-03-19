# Fin-ap: Fake Trading Interface — Design Spec

## Overview

A fake (paper) trading system with a reusable REST API backend and a proof-of-concept web interface. Users create accounts with a starting cash balance and place simulated buy/sell orders against real stock market data from Finnhub. The API is designed to be consumed by other projects independently of the web UI.

## Goals

- Acquire real-time stock data via Finnhub's free API
- Expose a clean REST API for simulated trading operations
- Provide a PoC web interface demonstrating the trading flow
- Make the API independently usable by other projects (auto-generated OpenAPI docs)

## Non-Goals (Out of Scope for PoC)

- User authentication / authorization
- Limit orders, stop orders, partial fills, order queuing
- Market hours enforcement
- Real-time websocket streaming
- Charts or advanced data visualization
- Crypto or forex (stocks only initially)
- Automated frontend tests

## Tech Stack

- **Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL
- **Frontend:** Next.js (React), TypeScript
- **External API:** Finnhub (free tier — 60 calls/minute)
- **Hosting:** GitHub

## Architecture

Four components:

1. **Finnhub API (external)** — Source of truth for stock quotes, company info, and market status.
2. **FastAPI backend** — Core REST API. Proxies and caches Finnhub data, manages accounts, executes trades, tracks portfolios. Auto-generates OpenAPI docs at `/docs`.
3. **PostgreSQL** — Persistent storage for accounts, trades, holdings, and price cache.
4. **Next.js frontend** — PoC web UI consuming the API. Fully decoupled — other projects can ignore it and hit the API directly.

Data flow: Finnhub → FastAPI → PostgreSQL. Next.js → FastAPI. Other projects → FastAPI.

### Cross-Cutting Concerns

- **CORS:** FastAPI backend configures CORS middleware to allow requests from the Next.js dev server origin (and configurable additional origins via `CORS_ORIGINS` env var).
- **Database migrations:** For the PoC, use SQLAlchemy `create_all()` on startup. No Alembic setup initially.
- **Finnhub rate limiting:** Handled reactively — catch 429 responses and return 503 to the client. The price cache is the primary defense against hitting the limit. No proactive rate limiter for PoC.

## Data Model

### accounts
| Column | Type | Description |
|--------|------|-------------|
| id | UUID (PK) | Account identifier |
| name | string | Account name |
| balance | decimal | Current cash balance |
| initial_balance | decimal | Starting amount for P/L calculation |
| created_at | timestamp | Creation time |
| updated_at | timestamp | Last update time |

### trades
| Column | Type | Description |
|--------|------|-------------|
| id | UUID (PK) | Trade identifier |
| account_id | UUID (FK → accounts) | Owning account |
| symbol | string | Stock ticker (e.g. "AAPL") |
| side | enum (BUY/SELL) | Trade direction |
| quantity | integer | Number of shares |
| price_per_share | decimal | Price at time of trade |
| total_cost | decimal | quantity × price_per_share |
| created_at | timestamp | Execution time |

### holdings
| Column | Type | Description |
|--------|------|-------------|
| id | UUID (PK) | Holding identifier |
| account_id | UUID (FK → accounts) | Owning account |
| symbol | string | Stock ticker |
| quantity | integer | Shares held |
| avg_cost_basis | decimal | Weighted average purchase price |
| updated_at | timestamp | Last update time |

Unique constraint on (`account_id`, `symbol`).

### price_cache
| Column | Type | Description |
|--------|------|-------------|
| symbol | string (PK) | Stock ticker |
| price | decimal | Cached price |
| fetched_at | timestamp | When price was fetched |

Stale after configurable TTL (default 60 seconds, set via `PRICE_CACHE_TTL_SECONDS` environment variable).

### Data Model Rules

- **Quantity** must be a positive integer. Fractional shares are not supported.
- **Avg cost basis on SELL:** Selling does not change `avg_cost_basis` — it only reduces `quantity`. The average cost basis reflects the weighted average of purchases only.
- **Holding deletion:** When a sell reduces `quantity` to 0, the holdings row is deleted. A subsequent buy of the same symbol creates a new row with a fresh cost basis.

## API Design

All endpoints return JSON. Accounts identified by UUID. No authentication for PoC.

### Account Endpoints
- `GET /api/accounts` — List all accounts. Returns `[{id, name, balance, created_at}]`.
- `POST /api/accounts` — Create account. Request: `{name: string, initial_balance: decimal}`. Both fields required. Returns the created account object.
- `GET /api/accounts/{id}` — Get account details. Returns `{id, name, balance, initial_balance, created_at, updated_at}`.
- `GET /api/accounts/{id}/summary` — Returns `{id, name, balance, portfolio_value, total_pnl, total_pnl_percent}`.
- `DELETE /api/accounts/{id}` — Delete account and all associated trades/holdings. Returns 204.

### Stock Data Endpoints
- `GET /api/stocks/search?q=apple` — Search symbols/company names via Finnhub. Returns `[{symbol, description}]`.
- `GET /api/stocks/{symbol}/quote` — Returns `{symbol, price, change, percent_change, high, low, open, previous_close, timestamp}`. Served from cache when fresh.
- `GET /api/stocks/{symbol}/profile` — Returns `{symbol, name, sector, logo, currency, exchange}`.

### Trade Endpoints
- `POST /api/trades` — Place a trade. Request: `{account_id: uuid, symbol: string, side: "BUY"|"SELL", quantity: integer}`. Price fetched at execution time. Returns `{id, account_id, symbol, side, quantity, price_per_share, total_cost, created_at}`.
- `GET /api/trades?account_id={id}&limit=50&offset=0` — Trade history for an account, newest first. Paginated with `limit` (default 50, max 200) and `offset`. Returns `{trades: [...], total: integer}`.

### Portfolio Endpoints
- `GET /api/portfolio?account_id={id}` — Returns `{holdings: [{symbol, quantity, avg_cost_basis, current_price, market_value, unrealized_pnl, unrealized_pnl_percent}], total_value: decimal}`.

### Trade Execution Flow
1. Validate: sufficient balance (buy) or sufficient shares (sell)
2. Fetch current price from Finnhub (or cache)
3. In a single database transaction:
   - Create trade record
   - Update account balance
   - Upsert holding: BUY increases quantity and recalculates weighted avg cost basis; SELL decreases quantity (cost basis unchanged). Delete holding row if quantity reaches 0.
4. Return executed trade

## Frontend (PoC)

Single-page dashboard layout:

**Account selection:** On first visit (or if no account exists), show a simple create-account dialog (name + starting balance). Account selector dropdown in the nav for switching between accounts.

**Top nav:** App name, page links (Dashboard, Portfolio, Trade History), account selector with balance.

**Dashboard (main view):**
- Summary cards: Cash Balance, Portfolio Value, Total P/L
- Holdings table: symbol, shares, avg cost, current price, market value, unrealized P/L

**Right sidebar — Trade form:**
- Stock symbol search with autocomplete
- BUY/SELL toggle
- Quantity input
- Estimated cost preview
- Submit button

**Additional pages (minimal):**
- Portfolio: expanded holdings view
- Trade History: chronological list of executed trades

## Error Handling

| Scenario | Response |
|----------|----------|
| Insufficient balance | 400 with current balance |
| Insufficient shares for sell | 400 with current holding quantity |
| Invalid symbol | 404 |
| Zero/negative/fractional quantity | 422 |
| Finnhub rate limited (429) | 503 with retry-after hint |
| Finnhub down | 503 — trades blocked, no stale prices |
| Account not found | 404 |

### Data Integrity
- Trade execution wrapped in a database transaction (all or nothing)
- Decimal precision for all monetary values (no floating point)

## Testing Strategy

### Backend Unit Tests (pytest)
- Trade logic: buy/sell validation, balance deduction, holding upsert, cost basis calculation
- API response shapes: correct status codes, error formats

### Integration Tests (pytest + test database)
- Full trade flow: create account → search stock → place buy → check portfolio → place sell → verify balance
- Finnhub caching: cache hit vs miss behavior
- Transaction integrity: concurrent trades don't corrupt balances

### Finnhub Mocking
- Tests use a mock Finnhub client injected via FastAPI dependency override
- No real API calls in tests

### Frontend
- Manual testing only for PoC
