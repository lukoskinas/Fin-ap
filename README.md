# Fin-ap

A fake (paper) trading system with a reusable REST API and proof-of-concept web interface. Place simulated buy/sell orders using real stock market data from Finnhub.

## Quick Start

### Prerequisites
- Docker and Docker Compose
- [Finnhub API key](https://finnhub.io/) (free tier)
- [Ollama](https://ollama.com/) with `mistral-nemo` model (for the trading agent)

### Setup

```bash
# Configure frontend API URL
cd frontend
cp .env.local.example .env.local
# Edit .env.local if accessing from another device on your network

# Start all services (DB + backend + frontend + agent)
docker compose up -d

# Rebuild after code changes
docker compose up -d --build

# Stop all services
docker compose down
```

Open http://localhost:3001 for the web UI.
Open http://localhost:8000/docs for the API documentation.

### LLM Trading Agent

The agent runs as a Docker Compose service alongside the other services. It uses a local Ollama LLM to make autonomous trading decisions every 30 minutes.

```bash
docker compose logs -f agent    # Watch agent trades
docker compose stop agent       # Stop the agent (other services stay up)
docker compose start agent      # Restart the agent
```

Agent configuration is set via environment variables in `docker-compose.yml`. See `agent/.env.example` for all available options.

### Local dev (without Docker, for tests/debugging)

```bash
# Backend
cd backend
pip install -e ".[dev]"
cp .env.example .env
# Edit .env and add your FINNHUB_API_KEY
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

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
