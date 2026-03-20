# News Feed Feature Design

## Overview

Add a news feed to Fin-ap using Finnhub's news API endpoints. The feature consists of a dedicated `/news` page with tabbed sections and a compact headline widget on the dashboard. News covers portfolio holdings (scoped to selected account), general market news, and any searched ticker.

## Approach

**Thin Proxy** — the backend acts as a caching pass-through to Finnhub's news endpoints. No per-article database modeling. Cached responses are stored as JSON blobs with a 30-minute TTL, matching the frontend's auto-refresh interval.

## Backend

### Finnhub Client Additions

Two new methods on `FinnhubClient`:

- **`get_company_news(symbol, from_date, to_date)`** — wraps Finnhub's `/company-news` endpoint. Returns a list of article dicts (headline, summary, source, url, image, datetime, related ticker).
- **`get_market_news(category="general")`** — wraps Finnhub's `/news` endpoint. Returns general market news articles.

### News Cache

A new `NewsCache` model similar to `PriceCache`:

- **Key:** `cache_key` (string, primary key) — e.g. `company:AAPL:2026-03-13:2026-03-20` or `market:general`
- **Value:** `data` (Text) — the full API response serialized as a JSON string. Text is simpler than JSONB since the data is never queried by content.
- **TTL field:** `fetched_at` (datetime) — used to determine freshness
- **TTL duration:** 30 minutes (configurable via `settings.news_cache_ttl_seconds`, default 1800)

Cache logic: check if a matching `cache_key` exists with `fetched_at` within TTL. If fresh, return cached data. If stale or missing, call Finnhub, store/update the cache row, return fresh data.

The `NewsCache` table will be auto-created by the existing `Base.metadata.create_all()` in `main.py`. No migration needed.

### News Router (`/api/news`)

Three endpoints:

#### `GET /api/news/company/{symbol}`

Returns news for a specific ticker.

- **Query params:** `from_date` (YYYY-MM-DD, default: 7 days ago), `to_date` (YYYY-MM-DD, default: today), `limit` (default: 20)
- **Used by:** Search tab on /news page
- **Cache key:** `company:{symbol}:{from_date}:{to_date}`
- **Invalid/unknown symbols:** Returns `{"articles": []}` (Finnhub returns an empty array for unknown symbols)

#### `GET /api/news/market`

Returns general market news.

- **Query params:** `limit` (default: 20)
- **Used by:** Market tab on /news page
- **Cache key:** `market:general`

#### `GET /api/news/portfolio/{account_id}`

Convenience endpoint that aggregates news for all holdings in an account.

- **Query params:** `from_date` (YYYY-MM-DD, default: 7 days ago), `to_date` (YYYY-MM-DD, default: today), `limit` (default: 20)
- **Logic:** Look up account's holdings (capped at 10 tickers, ordered by market value descending). Fetch company news for each held ticker concurrently using `asyncio.gather` (each individually cached, with a per-ticker limit of 10 articles). Merge all articles, sort by datetime descending, apply overall limit. If some ticker fetches fail, return partial results for the tickers that succeeded.
- **Used by:** My Portfolio tab on /news page, dashboard widget
- **Falls back to market news** if the account has no holdings

#### Response Shape (all endpoints)

```json
{
  "articles": [
    {
      "headline": "string",
      "summary": "string",
      "source": "string",
      "url": "string",
      "image": "string | null",
      "datetime": 1234567890,
      "related": "AAPL",
      "category": "company | market"  // injected by backend based on which endpoint sourced the article
    }
  ]
}
```

### Pydantic Schemas

Add `NewsArticle` and `NewsResponse` schemas to `schemas.py`, following the existing pattern with `model_config = {"from_attributes": True}`.

### Router Registration

Add `app.include_router(news.router)` in `main.py`, following the existing pattern.

## Frontend

### Dashboard Widget (`NewsWidget` component)

- Compact card matching existing `bg-gray-900 border border-gray-800 rounded-lg` styling
- Shows **3 latest headlines** from `/api/news/portfolio/{account_id}` for the selected account
- Each item: ticker badge (colored), headline text, source + relative time (e.g. "2h ago")
- "View All" link at the bottom navigating to `/news`
- Placed below the existing holdings/trade form row, full width
- Falls back to market news if the account has no holdings
- Fetches once on load (no auto-refresh on dashboard)
- Re-fetches when the selected account changes via `useAccount()` context

### /news Page (`app/news/page.tsx`)

#### Layout

- **Search bar** at the top — debounced text input (same pattern as TradeForm stock search)
  - When a ticker is searched: shows a small stock profile header (name, price, change) using existing `stocks.quote` + `stocks.profile` endpoints, with news results below
  - Typing a search auto-switches to the Search tab
- **Three tabs:** My Portfolio | Market | Search
  - Default active tab: My Portfolio
- **Date range selector** — dropdown defaulting to 7 days. Options: 24h, 7d, 30d
  - Applies to the currently active tab

#### Tab: My Portfolio

- Calls `/api/news/portfolio/{account_id}` for the selected account
- Shows rich article cards with images, summaries
- Scoped to selected account — switches when account changes

#### Tab: Market

- Calls `/api/news/market`
- Shows rich article cards with images, summaries

#### Tab: Search

- Activated when user types in the search bar
- Shows stock profile header (name, current price, change) above results
- Calls `/api/news/company/{symbol}` for the searched ticker
- Date range selector applies here too

#### Article Cards

- Thumbnail image on the left (fallback to generic icon if `image` is null)
- Headline (bold), summary snippet (2-3 lines, truncated), source name, relative timestamp, ticker badge
- Entire card is a clickable link opening the article URL in a new tab (`target="_blank"`)

#### Auto-refresh

- 30-minute polling interval via `setInterval` in a `useEffect`
- Clears and resets the interval when switching tabs
- Matches backend cache TTL

#### States

- **Loading:** Skeleton cards while fetching
- **Empty:** "No news found" message
- **Error:** Error message with retry option

### Navigation

Add "News" link to the `Nav` component, between existing links.

### API Client Additions (`api.ts`)

New `news` namespace:

- `news.portfolio(accountId, fromDate?, toDate?, limit?)` → calls `/api/news/portfolio/{accountId}`
- `news.market(limit?)` → calls `/api/news/market`
- `news.company(symbol, fromDate?, toDate?, limit?)` → calls `/api/news/company/{symbol}`

## Out of Scope

- Storing news articles permanently in the database
- "Mark as read" or bookmarking functionality
- Push notifications for breaking news
- Sentiment analysis or news-based trading signals
- WebSocket-based real-time news streaming
