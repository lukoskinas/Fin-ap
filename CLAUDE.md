# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. It should evolve alongside the project — update it as architecture, commands, or conventions change.

## Project Overview

Fin-ap is a paper trading system with a Python/FastAPI backend and Next.js frontend. It uses real stock market data from Finnhub for simulated buy/sell orders.

## Commands

### Docker (all services)
```bash
docker compose up -d                    # Start all services (DB + backend + frontend + agent + wsb-fetcher)
docker compose up -d --build            # Rebuild after code changes
docker compose down                     # Stop all services
docker compose logs -f backend          # Tail backend logs
docker compose logs -f frontend         # Tail frontend logs
docker compose logs -f agent            # Tail agent logs
docker compose logs -f wsb-fetcher      # Tail wsb-fetcher logs
docker compose stop agent               # Stop agent only (other services stay up)
docker compose start agent              # Restart agent
docker compose exec db psql -U finap -c "CREATE DATABASE finap_test;"  # One-time test DB setup
docker compose exec wsb-fetcher cat /data/wsb_trending.json  # View current trending tickers
```

### Backend (local dev — only needed for tests or debugging)
```bash
cd backend
pip install -e ".[dev]"    # Install with dev dependencies (requires venv)
uvicorn app.main:app --reload --port 8000   # Dev server (alternative to Docker)
pytest -v                  # Run all tests
pytest -v tests/test_trades.py             # Run single test file
pytest -v tests/test_trades.py::test_buy   # Run single test
```

### Frontend (local dev — alternative to Docker)
```bash
cd frontend
npm install
npm run dev       # Dev server at http://localhost:3001
npm run build     # Production build
```

### Ports
| Service            | Port | Notes                        |
|--------------------|------|------------------------------|
| Frontend (Next.js) | 3001 | Docker Compose or `npm run dev` |
| Backend (FastAPI)  | 8000 | Docker Compose or `uvicorn`  |
| PostgreSQL         | 5432 | Docker Compose               |
| Ollama WebUI       | 3000 | External — not part of Fin-ap|

### Environment Files
- `backend/.env` — requires `FINNHUB_API_KEY` (copy from `.env.example`); only used for local dev/tests
- `frontend/.env.local` — sets `NEXT_PUBLIC_API_URL` (copy from `.env.local.example`)
- `agent/.env` — agent config (account ID, model, watchlist, etc.); only used for local dev/tests
- `docker-compose.yml` — backend, agent, and wsb-fetcher env vars are set inline; DB connection uses `db` hostname for container networking

## Architecture

**Monorepo** with four independent apps sharing a PostgreSQL 16 database. All five services (database, backend, frontend, agent, wsb-fetcher) run as Docker Compose services (`docker-compose.yml`) with `restart: unless-stopped` so they persist across terminal closures and reboots.

### Backend (`backend/` — Dockerized via `backend/Dockerfile`)
- **FastAPI** with SQLAlchemy ORM, Pydantic schemas, and dependency injection
- **Four routers**: `accounts`, `stocks`, `trades`, `portfolio` — all under `/api/`
- **Finnhub integration** (`app/finnhub_client.py`): wraps finnhub-python with a `PriceCache` model for TTL-based caching to minimize API calls; TTL is 300s (`price_cache_ttl_seconds` in `config.py`) — Finnhub free tier allows 60 req/min, and accounts with many holdings can easily exceed this on cache misses, causing 503s
- **Trade execution** (`app/routers/trades.py`): fetches live price, validates balance/shares, updates holdings with weighted average cost basis, records trade, adjusts account balance; supports fractional shares and dollar-amount orders
- **Tests** use a real PostgreSQL test database (`finap_test`) with a `MockFinnhubClient` that returns fixed prices for AAPL/MSFT — no real API calls in tests

### Frontend (`frontend/` — Dockerized via `frontend/Dockerfile`)
- **Next.js 16** with React 19, TypeScript, Tailwind CSS v4
- **Important**: This Next.js version has breaking changes from training data. Read `node_modules/next/dist/docs/` before modifying Next.js-specific code (routing, APIs, etc.)
- **State**: React Context (`AccountContext`) manages selected account ID globally
- **API client** (`src/lib/api.ts`): typed fetch wrapper connecting to the backend; parses both string and array validation errors
- **Formatting** (`src/lib/format.ts`): `fmt()` utility for consistent number display across all components
- **Path alias**: `@/*` maps to `./src/*`

### Agent (`agent/` — Dockerized via `agent/Dockerfile`)
- **Autonomous LLM trader** using local Ollama (mistral-nemo) to make buy/sell decisions
- **Tick loop**: fetches portfolio + quotes → builds prompt → LLM proposes trades → guardrails validate → executes via backend API
- **Discovery**: reads trending WSB tickers from `/data/wsb_trending.json` (shared volume with wsb-fetcher), enriches with Finnhub data, caps at `DISCOVERY_MAX_CANDIDATES`
- **Configurable**: watchlist, tick interval (default 30min), guardrails (max trade value, position limits, etc.)
- **Can be stopped/started independently**: `docker compose stop agent` / `docker compose start agent`
- Connects to backend via Docker network (`http://backend:8000/api`) and Ollama on the host (`host.docker.internal:11434`)

### WSB Fetcher (`wsb-fetcher/` — Dockerized via `wsb-fetcher/Dockerfile`)
- **Standalone data service** that fetches trending r/wallstreetbets tickers from ApeWisdom API daily
- **Writes** `/data/wsb_trending.json` atomically to a shared Docker volume (`discovery-data`)
- **Config via env**: `WSB_FETCH_INTERVAL` (default 86400s/24h), `WSB_MAX_TICKERS` (default 20), `LOG_LEVEL`
- **No dependencies** on backend or agent — pure fetch-and-write loop
- **Troubleshooting**: `docker compose logs wsb-fetcher` to check fetch status; `docker compose exec wsb-fetcher cat /data/wsb_trending.json` to inspect the file; if the agent reports no discovery candidates, check that the wsb-fetcher has written the file and that the volume is shared

### Key Data Flow
Account selection (Nav) → Context provides account ID → Pages fetch data via API client → Backend queries DB + Finnhub → Returns computed P/L
