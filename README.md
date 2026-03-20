# Fin-ap

A fake (paper) trading system with a reusable REST API and proof-of-concept web interface. Place simulated buy/sell orders using real stock market data from Finnhub.

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 18+
- Docker (for PostgreSQL)
- [Finnhub API key](https://finnhub.io/) (free tier)

### Setup

```bash
# Start PostgreSQL
docker compose up -d

#Stop PostgresSQL
docker compose down

# Backend
cd backend
pip install -e ".[dev]"
cp .env.example .env
# Edit .env and add your FINNHUB_API_KEY
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000 for the web UI.
Open http://localhost:8000/docs for the API documentation.

## API

The REST API is designed to be used independently of the frontend. Full OpenAPI docs are auto-generated at `/docs`.

Key endpoints:
- `POST /api/accounts` — Create a trading account
- `GET /api/stocks/search?q=apple` — Search stocks
- `GET /api/stocks/{symbol}/quote` — Get stock quote
- `POST /api/trades` — Place a buy/sell order
- `GET /api/portfolio?account_id={id}` — View holdings with P/L

## Testing

```bash
cd backend
# Create test database (one time)
docker compose exec db psql -U finap -c "CREATE DATABASE finap_test;"
pytest -v
```
