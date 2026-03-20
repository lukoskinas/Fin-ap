# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. It should evolve alongside the project — update it as architecture, commands, or conventions change.

## Project Overview

Fin-ap is a paper trading system with a Python/FastAPI backend and Next.js frontend. It uses real stock market data from Finnhub for simulated buy/sell orders.

## Commands

### Docker (database + backend)
```bash
docker compose up -d                    # Start all services (DB + backend)
docker compose up -d --build            # Rebuild after backend code changes
docker compose down                     # Stop all services
docker compose logs -f backend          # Tail backend logs
docker compose exec db psql -U finap -c "CREATE DATABASE finap_test;"  # One-time test DB setup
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

### Frontend
```bash
cd frontend
npm install
npm run dev       # Dev server at http://localhost:3000
npm run build     # Production build
```

### Environment Files
- `backend/.env` — requires `FINNHUB_API_KEY` (copy from `.env.example`); only used for local dev/tests
- `frontend/.env.local` — sets `NEXT_PUBLIC_API_URL` (copy from `.env.local.example`)
- `docker-compose.yml` — backend env vars (DATABASE_URL, FINNHUB_API_KEY, etc.) are set inline; DB connection uses `db` hostname for container networking

## Architecture

**Monorepo** with two independent apps sharing a PostgreSQL 16 database. The database and backend run as Docker Compose services (`docker-compose.yml`) with `restart: unless-stopped` so they persist across terminal closures and reboots.

### Backend (`backend/` — Dockerized via `backend/Dockerfile`)
- **FastAPI** with SQLAlchemy ORM, Pydantic schemas, and dependency injection
- **Four routers**: `accounts`, `stocks`, `trades`, `portfolio` — all under `/api/`
- **Finnhub integration** (`app/finnhub_client.py`): wraps finnhub-python with a `PriceCache` model for TTL-based caching to minimize API calls
- **Trade execution** (`app/routers/trades.py`): fetches live price, validates balance/shares, updates holdings with weighted average cost basis, records trade, adjusts account balance
- **Tests** use a real PostgreSQL test database (`finap_test`) with a `MockFinnhubClient` that returns fixed prices for AAPL/MSFT — no real API calls in tests

### Frontend (`frontend/`)
- **Next.js 16** with React 19, TypeScript, Tailwind CSS v4
- **Important**: This Next.js version has breaking changes from training data. Read `node_modules/next/dist/docs/` before modifying Next.js-specific code (routing, APIs, etc.)
- **State**: React Context (`AccountContext`) manages selected account ID globally
- **API client** (`src/lib/api.ts`): typed fetch wrapper connecting to the backend
- **Path alias**: `@/*` maps to `./src/*`

### Key Data Flow
Account selection (Nav) → Context provides account ID → Pages fetch data via API client → Backend queries DB + Finnhub → Returns computed P/L
