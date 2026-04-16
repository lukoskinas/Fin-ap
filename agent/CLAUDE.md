# CLAUDE.md — LLM Trading Agent

## Overview

Autonomous trading agent that uses local Ollama LLMs to trade on Fin-ap.
Interacts with the backend exclusively via HTTP API — just another client.

## Commands

```bash
# Docker (recommended — runs as a Compose service)
docker compose up -d agent             # Start agent service
docker compose stop agent              # Stop agent (other services stay up)
docker compose start agent             # Restart agent
docker compose logs -f agent           # Tail agent logs

# Local dev (for tests or debugging)
cd agent
pip install -r requirements.txt        # Install dependencies
python -m agent                        # Run the agent
pytest -v                              # Run all tests
pytest -v tests/test_config.py         # Run single test file
```

## Architecture

- `config.py` — loads .env, validates required values
- `api_client.py` — typed HTTP wrapper around backend API
- `ollama_client.py` — Ollama SDK wrapper
- `prompt_builder.py` — assembles LLM prompt from market state
- `guardrails.py` — pluggable trade validation chain
- `discovery.py` — reads trending tickers from wsb-fetcher JSON file, enriches with Finnhub data, filters/sorts/caps
- `trader.py` — tick orchestrator: fetch → prompt → LLM → validate → execute
- `loop.py` — timer loop with error handling

## Key Design Decisions

- Single-turn prompts only — no conversation history between ticks
- LLM output uses `side` field (not `action`) to match backend's TradeCreate schema
- Agent injects `account_id` from config — LLM doesn't need to know it
- Guardrails all disabled by default — setting a config value activates a check
- `format="json"` used with Ollama; parser handles both bare arrays and wrapped objects
- Discovery reads symbols from `/data/wsb_trending.json` (shared Docker volume with wsb-fetcher), not from config
- Discovery candidates are sorted by absolute percent change and capped at `DISCOVERY_MAX_CANDIDATES`

## Discovery Pipeline

The agent discovers new trading candidates via a two-service pipeline:

1. **wsb-fetcher** (separate container): fetches trending r/wallstreetbets tickers from ApeWisdom API daily, writes `/data/wsb_trending.json` atomically
2. **Agent discovery** (`discovery.py`): reads that JSON file, fetches live Finnhub quotes/profiles, filters by `DISCOVERY_MIN_CHANGE`, sorts by abs(percent_change), caps at `DISCOVERY_MAX_CANDIDATES`

The two services share a `discovery-data` Docker volume. Discovery runs on its own cooldown (`DISCOVERY_INTERVAL`, default 900s).

### Discovery Troubleshooting

| Symptom | Check |
|---------|-------|
| `Discovery disabled` in agent logs | `DISCOVERY_TRENDING_FILE` env var is empty or unset |
| `Trending file not found` | wsb-fetcher hasn't run yet, or volume not shared — check `docker compose logs wsb-fetcher` |
| `No tickers in trending file` | ApeWisdom API returned empty results — check wsb-fetcher logs |
| `Scanned N symbols, found 0 candidates` | All tickers below `DISCOVERY_MIN_CHANGE` threshold, or all are held |
| wsb-fetcher logs show `Request failed` | ApeWisdom API is down or unreachable — fetcher retries on next interval |
| Agent not scanning discovery | Cooldown hasn't expired — wait for `DISCOVERY_INTERVAL` seconds |

### Discovery Config

| Env Var | Default | Description |
|---------|---------|-------------|
| `DISCOVERY_TRENDING_FILE` | `/data/wsb_trending.json` | Path to trending tickers JSON file |
| `DISCOVERY_MAX_CANDIDATES` | `10` | Max candidates to send to LLM |
| `DISCOVERY_INTERVAL` | `900` | Seconds between discovery runs |
| `DISCOVERY_MIN_CHANGE` | `1.0` | Min absolute percent change to qualify |
| `WSB_FETCH_INTERVAL` | `86400` | wsb-fetcher: seconds between API calls |
| `WSB_MAX_TICKERS` | `20` | wsb-fetcher: max tickers to save |
