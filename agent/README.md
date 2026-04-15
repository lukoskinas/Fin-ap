# LLM Trading Agent

Autonomous trading agent that uses a local Ollama LLM to make buy/sell decisions on Fin-ap.

## Running via Docker Compose (recommended)

The agent runs as a Docker Compose service alongside the rest of Fin-ap. It persists across SSH disconnects and reboots.

```bash
# Start everything (from repo root)
docker compose up -d

# Agent-only commands
docker compose logs -f agent    # Watch trades in real time
docker compose stop agent       # Stop the agent (other services stay up)
docker compose start agent      # Restart the agent
```

Configuration is set via environment variables in `docker-compose.yml`.

## Running locally

```bash
cd agent
cp .env.example .env
# Edit .env — set ACCOUNT_ID at minimum
pip install -r requirements.txt
python -m agent
```

## Configuration

See `.env.example` for all options. Key settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `ACCOUNT_ID` | (required) | Fin-ap account UUID to trade on |
| `OLLAMA_MODEL` | `mistral-nemo:latest` | Ollama model for trade decisions |
| `TICK_INTERVAL` | `300` | Seconds between trade ticks |
| `WATCHLIST` | `AAPL,MSFT,GOOGL,NVDA,AMZN` | Symbols to monitor |

## Tests

```bash
cd agent
pytest -v
```
