# LLM Trading Agent — Design Spec

## Overview

An autonomous trading agent that uses a local Ollama LLM to analyze market data and place trades on the Fin-ap paper trading platform. The agent is a standalone Python project that interacts with the backend exclusively through the existing HTTP API — it is just another user of the app.

**Models:** mistral-nemo:latest or llama3.1:8b (~8K context, running on 2080ti)
**Architecture:** Single-prompt loop per tick, designed to evolve toward a multi-phase pipeline

## Project Structure

```
agent/
├── CLAUDE.md
├── requirements.txt       # requests, ollama>=0.4
├── .env.example
├── .env                   # gitignored
├── agent/
│   ├── __init__.py
│   ├── __main__.py        # Entry point: python -m agent
│   ├── config.py          # Loads .env config
│   ├── api_client.py      # Typed wrapper around backend HTTP API
│   ├── ollama_client.py   # Ollama SDK wrapper (model selection, prompt, response parsing)
│   ├── prompt_builder.py  # Assembles prompt from portfolio state, quotes, history, guardrails
│   ├── guardrails.py      # Pluggable chain of trade validation checks
│   ├── trader.py          # Orchestrator: fetch → prompt → LLM → validate → execute
│   └── loop.py            # Timer loop with error handling and logging
└── tests/
    └── ...
```

The agent lives in a top-level `agent/` directory alongside `backend/` and `frontend/`. It has its own dependencies, config, and `CLAUDE.md`. Run with `python -m agent` from the `agent/` directory.

## Data Flow — Tick Lifecycle

Each tick follows this pipeline:

```
FETCH STATE → BUILD PROMPT → CALL OLLAMA → PARSE RESPONSE → GUARDRAILS → EXECUTE TRADES
```

### 1. Fetch State (api_client.py)

Calls the backend API to gather everything the LLM needs:

- `GET /api/accounts/{id}/summary` → returns `balance`, `portfolio_value`, `total_pnl`, `total_pnl_percent`. The prompt uses `balance` as cash and `total_pnl_percent` for the P&L display.
- `GET /api/portfolio?account_id={id}` → current holdings with `symbol`, `quantity`, `avg_cost_basis`, `current_price`, `market_value`, `unrealized_pnl`, `unrealized_pnl_percent`
- `GET /api/stocks/{symbol}/quote` for each watchlist symbol not already in holdings → returns `price`, `change`, `percent_change`
- `GET /api/trades?account_id={id}&limit=10` → recent trade history with `symbol`, `side`, `quantity`, `price_per_share`, `created_at`

All fetched quotes (from both portfolio holdings and watchlist) are collected into a `quotes: dict[str, float]` mapping symbol to current price. This is passed to both the prompt builder and the guardrail context.

### 2. Build Prompt (prompt_builder.py)

Assembles a compact prompt that fits well within 8K context:

```
You are a stock trading agent. Analyze the market data and decide trades.

ACCOUNT: $10,450.00 cash | Total P&L: +2.3%

HOLDINGS:
  AAPL: 10 shares @ avg $178.20 | now $182.50 | P&L: +$43.00 (+2.4%)
  MSFT: 5 shares @ avg $410.00 | now $416.40 | P&L: +$32.00 (+1.6%)

WATCHLIST QUOTES:
  GOOGL: $141.80 (+1.2%)
  NVDA: $875.30 (-0.8%)

RECENT TRADES (last 10):
  2026-03-19 BUY AAPL x5 @ $182.50
  2026-03-18 SELL MSFT x2 @ $415.00

RULES:
- Respond ONLY with valid JSON
- Format: {"trades": [{"side": "BUY"|"SELL", "symbol": "...", "quantity": N}, ...]}
- Use an empty array if no trades: {"trades": []}
- Only trade symbols listed above. Only trade if you have conviction.

Respond with JSON only, no explanation.
```

**Note on field naming:** The LLM output uses `side` (not `action`) to match the backend's `TradeCreate` schema. The agent injects `account_id` from config when constructing the API request body — the LLM does not need to know the account ID.

**Token budget:** The prompt should stay well under 8K tokens. If holdings grow large (20+ positions), the prompt builder truncates trade history first (reduce `RECENT_TRADES_LIMIT`), then omits watchlist symbols that overlap with holdings. An estimated token count is logged each tick at INFO level.

The prompt builder is a standalone module so additional phase-specific builders can be added later without modifying existing code.

### 3. Call Ollama (ollama_client.py)

```python
response = ollama.chat(
    model=config.ollama_model,
    messages=[{"role": "user", "content": prompt}],
    format="json",
    options={"temperature": config.ollama_temperature}
)
```

Key decisions:
- **Single-turn only** — no conversation history between ticks. The LLM's "memory" comes from the portfolio state and trade history in the prompt.
- **`format: "json"`** — Ollama's built-in JSON mode constrains output to valid JSON.
- **No streaming** — wait for complete response, parse as a whole.
- **Configurable timeout** — default 120s, generous for 8B models on 2080ti (typical response: 5-15s).

### 4. Parse Response

- Expects a JSON object: `{"trades": [{"side": "BUY"|"SELL", "symbol": "...", "quantity": N}]}`
- **Flexible unwrapping:** If the top-level JSON is an object with a single key whose value is a list, use that list. If it's a bare array, use it directly. This handles the tendency of small models to wrap arrays in objects.
- **Strict field validation:** each trade must have `side` (one of `"BUY"`, `"SELL"`), `symbol` (string), `quantity` (positive integer). Missing or wrong-typed fields → reject that trade, log, continue with valid ones.
- **Sanity validation** (distinct from guardrails — always active): symbol must be in the watchlist or current holdings; quantity must be > 0 and <= 10,000. Trades failing sanity checks are logged and dropped before reaching guardrails.
- On complete parse failure (invalid JSON, no valid trades): log raw response, skip this tick

### 5. Guardrail Validation (guardrails.py)

Each proposed trade passes through a chain of independent check functions:

```python
@dataclass
class TradeProposal:
    side: str        # "BUY" or "SELL"
    symbol: str
    quantity: int

@dataclass
class GuardrailResult:
    approved: bool
    reason: str | None

# Each guardrail: (proposal, context) -> GuardrailResult
# Context contains: account summary, holdings, recent trades, quotes (dict[str, float]), config

def validate(proposal, context, config) -> GuardrailResult:
    for check in get_active_guardrails(config):
        result = check(proposal, context)
        if not result.approved:
            return result  # First rejection stops the chain
    return GuardrailResult(approved=True, reason=None)
```

**Planned guardrails** (all disabled by default — setting a config value activates the check):
- Max trade value (max $ per single trade)
- Max trades per day (max trades in 24h window)
- Max position percent (max % of portfolio in one stock)
- Min cash reserve percent (min % to keep as cash)
- Trade cooldown (min time between trades on same symbol)

**Design principles:**
- Adding a guardrail = write a check function + add a config variable
- `get_active_guardrails()` returns only checks whose config values are set
- All disabled initially — every trade passes through
- Fail-closed on guardrail errors — exceptions reject the trade

### 6. Execute Trades (api_client.py)

- `POST /api/trades` for each approved trade
- Log success/failure per trade
- If a trade fails (insufficient balance, bad symbol, etc.), log and continue with remaining trades

**Error handling across all steps:** Failures at any step are logged and the tick is skipped. The agent retries on the next tick. No crash loops.

## Startup Behavior

When the agent starts (`python -m agent`), it performs these validation steps before entering the tick loop:

1. **Load config** — read `.env`, validate all required values are present (`ACCOUNT_ID`, `API_BASE_URL`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `WATCHLIST`). Fail fast with a clear error if any are missing.
2. **Verify API connectivity** — `GET /api/accounts/{ACCOUNT_ID}/summary`. Fail fast if the backend is unreachable or the account doesn't exist.
3. **Verify Ollama connectivity** — call `ollama.list()` to confirm Ollama is running and the configured model is available. Fail fast if not.
4. **Run first tick immediately** — don't wait `TICK_INTERVAL` seconds before the first trade cycle.
5. **Enter tick loop** — subsequent ticks run every `TICK_INTERVAL` seconds.

The tick counter starts at 1 on each startup (not persisted across restarts).

## Market Hours

The agent runs continuously regardless of market hours. Finnhub returns the last known price outside market hours, which is fine for paper trading — the agent can still place trades at stale prices. This keeps the design simple. A market-hours-aware mode can be added as a future guardrail if needed.

## Configuration

All config via environment variables loaded from `agent/.env`:

```env
# Connection
API_BASE_URL=http://localhost:8000/api
OLLAMA_BASE_URL=http://localhost:11434
ACCOUNT_ID=                               # UUID — created manually via frontend/API first

# LLM
OLLAMA_MODEL=mistral-nemo:latest
OLLAMA_TEMPERATURE=0.3
OLLAMA_TIMEOUT=120

# Agent Behavior
TICK_INTERVAL=300                         # Seconds between ticks (default 5 min)
WATCHLIST=AAPL,MSFT,GOOGL,NVDA,AMZN
RECENT_TRADES_LIMIT=10
LOG_LEVEL=INFO                            # DEBUG for full prompts/responses

# Guardrails (all optional, empty = disabled)
MAX_TRADE_VALUE=
MAX_TRADES_PER_DAY=
MAX_POSITION_PERCENT=
MIN_CASH_RESERVE_PERCENT=
TRADE_COOLDOWN_SECONDS=
```

Account creation is manual — create via frontend or API, then set `ACCOUNT_ID`.

## Logging & Observability

Standard Python `logging` module, structured output to console:

```
2026-03-19 10:00:05 INFO  [tick:42] Starting tick
2026-03-19 10:00:05 INFO  [fetch] Portfolio: $10,450.00 cash, 2 holdings, P&L +2.3%
2026-03-19 10:00:06 INFO  [fetch] Quotes: AAPL=$182.50 MSFT=$416.40 GOOGL=$141.80 NVDA=$875.30
2026-03-19 10:00:06 INFO  [prompt] Prompt built: 487 tokens (estimated)
2026-03-19 10:00:14 INFO  [ollama] Response received in 8.2s
2026-03-19 10:00:14 INFO  [parse] Parsed 2 trade proposals
2026-03-19 10:00:14 INFO  [trade] PROPOSAL: BUY NVDA x2
2026-03-19 10:00:14 INFO  [guardrails] BUY NVDA x2 → APPROVED
2026-03-19 10:00:14 INFO  [execute] BUY NVDA x2 @ $875.30 → SUCCESS
2026-03-19 10:00:14 INFO  [trade] PROPOSAL: SELL AAPL x3
2026-03-19 10:00:14 INFO  [guardrails] SELL AAPL x3 → APPROVED
2026-03-19 10:00:14 INFO  [execute] SELL AAPL x3 @ $182.50 → SUCCESS
2026-03-19 10:00:14 INFO  [tick:42] Completed: 2 proposed, 2 approved, 2 executed
2026-03-19 10:00:14 INFO  [loop] Next tick in 300s
```

- **INFO:** tick lifecycle, state summaries, proposals, guardrail decisions, execution results
- **DEBUG:** full prompt text, raw LLM response JSON
- **ERROR:** API failures, parse failures, guardrail exceptions, trade execution failures
- Raw LLM response always logged on parse failure for debugging

## Extensibility — Path to Multi-Phase Pipeline

The architecture is designed so each future capability is additive:

### Multi-phase pipeline (Approach B)
- `trader.py` orchestrator gains additional steps in sequence
- Each phase gets its own prompt builder in `prompt_builder.py` (e.g., `build_analysis_prompt()`, `build_decision_prompt()`, `build_reflection_prompt()`)
- Output of one phase feeds as input to the next

### Stock discovery
- Currently the watchlist is static in `.env`
- A discovery phase runs less frequently (e.g., daily), calls `GET /api/stocks/search`, and updates the watchlist
- Watchlist moves from config to a local JSON file that the discovery phase writes and the trading loop reads

### Strategy memory / reflection
- A local JSON or SQLite file stores the LLM's trade rationale and outcomes
- A reflection prompt builder reads this history and asks the LLM to assess performance
- Purely additive — new files, new builder, new phase

### Key principle
Each extension is a new module + a new step in the pipeline. Existing modules (`api_client.py`, `guardrails.py`, `ollama_client.py`) remain unchanged.

## Testing Strategy

Tests live in `agent/tests/` and mock both external dependencies (no real API or Ollama calls in tests).

**Mocks:**
- `api_client.py` — mock HTTP responses with fixed portfolio/quote/trade data (similar to backend's `MockFinnhubClient` pattern)
- `ollama_client.py` — mock to return predetermined JSON responses

**What to test:**
- **Prompt builder:** Given a portfolio state + quotes + trade history, assert the prompt string contains the expected data and stays within token budget
- **Response parser:** Valid JSON arrays, wrapped objects, malformed JSON, missing fields, wrong types, out-of-range quantities, unknown symbols — all produce the correct parse/reject behavior
- **Guardrails:** Each guardrail check in isolation — approved when within limits, rejected with reason when exceeded, rejected on exceptions
- **Trader orchestrator:** Full tick lifecycle with mocked API client and Ollama client — verify correct sequence of calls and that only approved trades are executed
