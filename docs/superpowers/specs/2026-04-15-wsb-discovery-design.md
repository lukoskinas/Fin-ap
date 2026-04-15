# WSB-Powered Discovery — Design Spec

**Date:** 2026-04-15
**Goal:** Replace the static `DISCOVERY_SYMBOLS` config with an automated pipeline that pulls trending tickers from r/wallstreetbets via ApeWisdom, making discovery fully autonomous.

## Overview

Two-process architecture:

1. **wsb-fetcher** — a standalone Docker service that hits the ApeWisdom API once per day, writes the top 20 trending WSB tickers to a shared JSON file, then sleeps.
2. **agent** — reads that file during its existing discovery cycle, fetches live Finnhub quotes for each ticker, filters by daily % change, caps at N candidates, and injects them into the LLM trading prompt.

The fetcher decides *what to look at*. The agent decides *what's interesting* (via real-time Finnhub data) and *what to do about it* (via the LLM).

## Data Flow

```
ApeWisdom API (daily)
      |
wsb-fetcher service
      |
/data/wsb_trending.json  (shared Docker volume)
      |
agent Discovery module (every DISCOVERY_INTERVAL)
      |
Finnhub quotes + profiles (real-time enrichment)
      |
min_change filter + max_candidates cap
      |
LLM trading prompt ("DISCOVERY CANDIDATES" section)
```

## Component 1: wsb-fetcher Service

### Location

New directory: `wsb-fetcher/` at the project root (sibling to `agent/`, `backend/`, `frontend/`).

### Files

| File | Purpose |
|------|---------|
| `wsb-fetcher/fetcher.py` | Main script: fetch, write, sleep loop |
| `wsb-fetcher/Dockerfile` | Python 3.12 slim image, runs `fetcher.py` |
| `wsb-fetcher/requirements.txt` | `requests>=2.31` |

### Behavior

1. On startup, immediately fetch from `GET https://apewisdom.io/api/v1.0/filter/wallstreetbets`
2. Take the top 20 results sorted by rank
3. Write to `/data/wsb_trending.json` (atomic write via temp file + rename)
4. Log what was written
5. Sleep 24 hours
6. Repeat from step 1

### Output File Format

```json
{
  "fetched_at": "2026-04-15T12:00:00Z",
  "source": "apewisdom/wallstreetbets",
  "tickers": [
    {"symbol": "GME", "mentions": 842, "upvotes": 3201, "rank": 1},
    {"symbol": "TSLA", "mentions": 631, "upvotes": 2100, "rank": 2}
  ]
}
```

### Error Handling

- If ApeWisdom is unreachable or returns non-200: log a warning, keep the existing file intact, sleep and retry next cycle.
- If the response JSON is malformed or missing expected fields: log a warning, do not overwrite the existing file.
- Atomic writes (write to temp file, then `os.replace()`) prevent the agent from reading a half-written file.

### Configuration

| Env Var | Default | Description |
|---------|---------|-------------|
| `WSB_FETCH_INTERVAL` | `86400` | Seconds between fetches (24h) |
| `WSB_TRENDING_FILE` | `/data/wsb_trending.json` | Output file path |
| `WSB_MAX_TICKERS` | `20` | How many top tickers to write |
| `LOG_LEVEL` | `INFO` | Logging level |

## Component 2: Discovery Module Changes

### Modified Files

| File | Change |
|------|--------|
| `agent/agent/discovery.py` | Read symbols from JSON file instead of constructor arg; add `max_candidates` cap |
| `agent/agent/config.py` | Replace `discovery_symbols` with `discovery_trending_file` and `discovery_max_candidates` |
| `agent/agent/__main__.py` | Update `Discovery` construction to use new config fields |
| `agent/.env.example` | Update discovery config section |
| `agent/tests/test_discovery.py` | Update tests for file-based symbol loading and candidate cap |
| `agent/tests/test_config.py` | Update config tests for new fields |

### Discovery Class Changes

**Constructor:** `Discovery(api, trending_file, min_change, interval, max_candidates)`
- `trending_file: str` — path to the JSON file written by wsb-fetcher
- `max_candidates: int` — max candidates returned after filtering

**New method:** `_load_symbols() -> list[str]`
- Reads the JSON file, returns the list of ticker symbols
- If file doesn't exist: returns `[]`, logs warning
- If file is unparseable: returns `[]`, logs warning
- Called by `run()` each time, so it picks up new data without agent restart

**Modified method:** `run(held_symbols) -> list[dict]`
- Calls `_load_symbols()` instead of using `self._symbols`
- After `min_change` filtering, sorts candidates by `abs(percent_change)` descending
- Truncates to `self._max_candidates`
- Returns the capped list

**Modified method:** `maybe_run(held_symbols) -> list[dict] | None`
- Checks if `trending_file` is set (non-empty) instead of checking `self._symbols`
- If `_load_symbols()` returns an empty list (file missing, malformed, or empty), returns `None` (same as "disabled" behavior today)

### Config Changes

**Removed:**
- `DISCOVERY_SYMBOLS` — no longer needed

**Added:**
| Env Var | Default | Config Field | Description |
|---------|---------|-------------|-------------|
| `DISCOVERY_TRENDING_FILE` | `/data/wsb_trending.json` | `discovery_trending_file` | Path to trending tickers JSON |
| `DISCOVERY_MAX_CANDIDATES` | `10` | `discovery_max_candidates` | Max candidates sent to the LLM |

**Kept unchanged:**
- `DISCOVERY_INTERVAL` (default 900) — how often the agent runs the discovery scan
- `DISCOVERY_MIN_CHANGE` (default 1.0) — minimum absolute daily % change to pass filter

## Component 3: Docker Compose Changes

### New Service

```yaml
wsb-fetcher:
  build: ./wsb-fetcher
  restart: unless-stopped
  volumes:
    - discovery-data:/data
  environment:
    WSB_FETCH_INTERVAL: "86400"
    WSB_MAX_TICKERS: "20"
    LOG_LEVEL: INFO
```

### Agent Service Changes

```yaml
agent:
  # ... existing config ...
  volumes:
    - ./agent/strategy.md:/app/strategy.md
    - ./agent/logs:/app/logs
    - discovery-data:/data          # NEW: shared volume
  environment:
    # ... existing env vars ...
    DISCOVERY_TRENDING_FILE: /data/wsb_trending.json   # NEW
    DISCOVERY_MAX_CANDIDATES: "10"                      # NEW
    # DISCOVERY_SYMBOLS removed
```

### New Volume

```yaml
volumes:
  pgdata:
  discovery-data:    # NEW: shared between wsb-fetcher and agent
```

### Startup Order

No `depends_on` between wsb-fetcher and agent. If the fetcher hasn't run yet, the agent finds no file, `_load_symbols()` returns `[]`, and discovery is effectively skipped. Once the file appears, the agent picks it up on the next discovery cycle. Fully graceful.

## What Doesn't Change

- `agent/agent/trader.py` — no changes, calls `discovery.maybe_run()` the same way
- `agent/agent/prompt_builder.py` — no changes, receives the same candidate dicts
- `agent/agent/guardrails.py` — no changes
- `agent/agent/loop.py` — no changes
- Backend — no changes
- Frontend — no changes

## Testing

### wsb-fetcher

- Test that the fetcher parses ApeWisdom response correctly and writes expected JSON format
- Test that it caps at `WSB_MAX_TICKERS`
- Test error handling: bad HTTP response, malformed JSON, network timeout
- Test atomic write: existing file is not corrupted on failure

### Discovery module

- Test `_load_symbols()` reads from file correctly
- Test `_load_symbols()` returns `[]` when file missing or malformed
- Test `max_candidates` cap: 20 symbols pass `min_change`, only top 10 by abs % change returned
- Test sorting: candidates ordered by abs(percent_change) descending
- Existing tests updated: replace `symbols=` constructor arg with `trending_file=` pointing to a temp file
