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
- `trader.py` — tick orchestrator: fetch → prompt → LLM → validate → execute
- `loop.py` — timer loop with error handling

## Key Design Decisions

- Single-turn prompts only — no conversation history between ticks
- LLM output uses `side` field (not `action`) to match backend's TradeCreate schema
- Agent injects `account_id` from config — LLM doesn't need to know it
- Guardrails all disabled by default — setting a config value activates a check
- `format="json"` used with Ollama; parser handles both bare arrays and wrapped objects
