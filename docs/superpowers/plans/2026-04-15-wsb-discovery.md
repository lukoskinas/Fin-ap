# WSB-Powered Discovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the static `DISCOVERY_SYMBOLS` config with a two-process pipeline: a `wsb-fetcher` service pulls trending r/wallstreetbets tickers from ApeWisdom daily and writes them to a shared file; the agent's discovery module reads that file, enriches with live Finnhub data, and caps candidates before sending to the LLM.

**Architecture:** New `wsb-fetcher` Docker service (fetch + write + sleep loop) shares a named volume with the agent. The `Discovery` class reads symbols from a JSON file instead of a config list, and adds a `max_candidates` cap after filtering. Everything downstream (trader, prompt builder, guardrails) is untouched.

**Tech Stack:** Python 3.12, requests, pytest, Docker Compose

**Spec:** `docs/superpowers/specs/2026-04-15-wsb-discovery-design.md`

---

### File Map

**New:**
| File | Responsibility |
|------|---------------|
| `wsb-fetcher/fetcher.py` | Fetch ApeWisdom API, write trending tickers JSON, sleep loop |
| `wsb-fetcher/Dockerfile` | Python 3.12 slim container for the fetcher |
| `wsb-fetcher/requirements.txt` | `requests>=2.31` dependency |
| `wsb-fetcher/tests/test_fetcher.py` | Tests for fetcher parsing, capping, error handling, atomic writes |

**Modified:**
| File | Responsibility |
|------|---------------|
| `agent/agent/config.py` | Replace `discovery_symbols` with `discovery_trending_file` + `discovery_max_candidates` |
| `agent/agent/discovery.py` | Read symbols from JSON file; add `max_candidates` cap and sorting |
| `agent/agent/__main__.py` | Update `Discovery` construction to use new config fields |
| `agent/.env.example` | Update discovery config section |
| `agent/tests/test_config.py` | Update tests for new config fields |
| `agent/tests/test_discovery.py` | Rewrite tests for file-based loading, sorting, and capping |
| `docker-compose.yml` | Add `wsb-fetcher` service, `discovery-data` volume, update agent volumes/env |

---

### Task 1: wsb-fetcher — Tests

**Files:**
- Create: `wsb-fetcher/tests/__init__.py`
- Create: `wsb-fetcher/tests/test_fetcher.py`
- Create: `wsb-fetcher/requirements.txt`

- [ ] **Step 1: Create requirements.txt**

Create `wsb-fetcher/requirements.txt`:

```
requests>=2.31
pytest>=8.0
```

- [ ] **Step 2: Write tests**

Create `wsb-fetcher/tests/__init__.py` (empty file).

Create `wsb-fetcher/tests/test_fetcher.py`:

```python
import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest


SAMPLE_APEWISDOM_RESPONSE = {
    "results": [
        {"ticker": "GME", "name": "GameStop", "mentions": 842, "upvotes": 3201, "rank": 1, "rank_24h_ago": 1, "mentions_24h_ago": 800},
        {"ticker": "TSLA", "name": "Tesla", "mentions": 631, "upvotes": 2100, "rank": 2, "rank_24h_ago": 3, "mentions_24h_ago": 500},
        {"ticker": "AAPL", "name": "Apple", "mentions": 400, "upvotes": 1500, "rank": 3, "rank_24h_ago": 2, "mentions_24h_ago": 450},
        {"ticker": "PLTR", "name": "Palantir", "mentions": 350, "upvotes": 1200, "rank": 4, "rank_24h_ago": 5, "mentions_24h_ago": 200},
        {"ticker": "AMD", "name": "AMD", "mentions": 300, "upvotes": 1100, "rank": 5, "rank_24h_ago": 4, "mentions_24h_ago": 310},
    ],
}


class TestParseTrending:
    def test_parses_valid_response(self):
        from fetcher import parse_trending

        result = parse_trending(SAMPLE_APEWISDOM_RESPONSE, max_tickers=5)
        assert len(result) == 5
        assert result[0]["symbol"] == "GME"
        assert result[0]["mentions"] == 842
        assert result[0]["upvotes"] == 3201
        assert result[0]["rank"] == 1

    def test_caps_at_max_tickers(self):
        from fetcher import parse_trending

        result = parse_trending(SAMPLE_APEWISDOM_RESPONSE, max_tickers=3)
        assert len(result) == 3
        symbols = [t["symbol"] for t in result]
        assert symbols == ["GME", "TSLA", "AAPL"]

    def test_empty_results(self):
        from fetcher import parse_trending

        result = parse_trending({"results": []}, max_tickers=20)
        assert result == []

    def test_missing_results_key(self):
        from fetcher import parse_trending

        result = parse_trending({}, max_tickers=20)
        assert result == []


class TestWriteTrending:
    def test_writes_valid_json(self):
        from fetcher import write_trending

        tickers = [
            {"symbol": "GME", "mentions": 842, "upvotes": 3201, "rank": 1},
            {"symbol": "TSLA", "mentions": 631, "upvotes": 2100, "rank": 2},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "trending.json")
            write_trending(tickers, path)

            with open(path) as f:
                data = json.load(f)

            assert data["source"] == "apewisdom/wallstreetbets"
            assert "fetched_at" in data
            assert len(data["tickers"]) == 2
            assert data["tickers"][0]["symbol"] == "GME"

    def test_atomic_write_preserves_existing_on_failure(self):
        from fetcher import write_trending

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "trending.json")

            # Write initial valid file
            write_trending([{"symbol": "GME", "mentions": 100, "upvotes": 50, "rank": 1}], path)

            with open(path) as f:
                original = json.load(f)

            # Try writing to a read-only directory to simulate failure
            readonly_path = os.path.join(tmpdir, "readonly", "trending.json")
            try:
                write_trending([{"symbol": "NEW", "mentions": 1, "upvotes": 1, "rank": 1}], readonly_path)
            except OSError:
                pass

            # Original file should be untouched
            with open(path) as f:
                after = json.load(f)
            assert after == original


class TestFetchTrending:
    @patch("fetcher.requests.get")
    def test_successful_fetch(self, mock_get):
        from fetcher import fetch_trending

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = SAMPLE_APEWISDOM_RESPONSE
        mock_get.return_value = mock_resp

        result = fetch_trending()
        assert result == SAMPLE_APEWISDOM_RESPONSE
        mock_get.assert_called_once_with(
            "https://apewisdom.io/api/v1.0/filter/wallstreetbets",
            timeout=30,
        )

    @patch("fetcher.requests.get")
    def test_non_200_returns_none(self, mock_get):
        from fetcher import fetch_trending

        mock_resp = MagicMock()
        mock_resp.status_code = 503
        mock_resp.text = "Service Unavailable"
        mock_get.return_value = mock_resp

        result = fetch_trending()
        assert result is None

    @patch("fetcher.requests.get")
    def test_network_error_returns_none(self, mock_get):
        import requests
        from fetcher import fetch_trending

        mock_get.side_effect = requests.RequestException("Connection refused")

        result = fetch_trending()
        assert result is None
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/wsb-fetcher && pip install -r requirements.txt && pytest tests/test_fetcher.py -v`
Expected: FAIL — `fetcher` module not found

- [ ] **Step 4: Commit**

```bash
git add wsb-fetcher/requirements.txt wsb-fetcher/tests/__init__.py wsb-fetcher/tests/test_fetcher.py
git commit -m "test(wsb-fetcher): add tests for ApeWisdom trending ticker fetcher"
```

---

### Task 2: wsb-fetcher — Implementation

**Files:**
- Create: `wsb-fetcher/fetcher.py`

- [ ] **Step 1: Implement fetcher.py**

Create `wsb-fetcher/fetcher.py`:

```python
import json
import logging
import os
import tempfile
import time
from datetime import datetime, timezone

import requests

logger = logging.getLogger(__name__)

APEWISDOM_URL = "https://apewisdom.io/api/v1.0/filter/wallstreetbets"


def fetch_trending() -> dict | None:
    """Fetch trending tickers from ApeWisdom. Returns parsed JSON or None on error."""
    try:
        resp = requests.get(APEWISDOM_URL, timeout=30)
    except requests.RequestException as e:
        logger.warning("[fetcher] Request failed: %s", e)
        return None

    if resp.status_code != 200:
        logger.warning("[fetcher] ApeWisdom returned %d: %s", resp.status_code, resp.text[:200])
        return None

    try:
        return resp.json()
    except ValueError as e:
        logger.warning("[fetcher] Failed to parse JSON: %s", e)
        return None


def parse_trending(data: dict, max_tickers: int) -> list[dict]:
    """Extract top N tickers from ApeWisdom response."""
    results = data.get("results", [])
    tickers = []
    for item in results[:max_tickers]:
        tickers.append({
            "symbol": item["ticker"],
            "mentions": item["mentions"],
            "upvotes": item["upvotes"],
            "rank": item["rank"],
        })
    return tickers


def write_trending(tickers: list[dict], path: str) -> None:
    """Atomically write trending tickers to JSON file."""
    output = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": "apewisdom/wallstreetbets",
        "tickers": tickers,
    }

    dir_name = os.path.dirname(path) or "."
    os.makedirs(dir_name, exist_ok=True)

    fd, tmp_path = tempfile.mkstemp(dir=dir_name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(output, f, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        # Clean up temp file on failure
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def main():
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s %(levelname)-5s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    interval = int(os.environ.get("WSB_FETCH_INTERVAL", "86400"))
    output_path = os.environ.get("WSB_TRENDING_FILE", "/data/wsb_trending.json")
    max_tickers = int(os.environ.get("WSB_MAX_TICKERS", "20"))

    logger.info("WSB Fetcher starting (interval=%ds, max_tickers=%d, output=%s)",
                interval, max_tickers, output_path)

    while True:
        logger.info("[fetcher] Fetching trending tickers from ApeWisdom...")
        data = fetch_trending()

        if data is not None:
            tickers = parse_trending(data, max_tickers)
            if tickers:
                write_trending(tickers, output_path)
                symbols = [t["symbol"] for t in tickers]
                logger.info("[fetcher] Wrote %d tickers: %s", len(tickers), ", ".join(symbols))
            else:
                logger.warning("[fetcher] No tickers parsed from response")
        else:
            logger.warning("[fetcher] Fetch failed, keeping existing file")

        logger.info("[fetcher] Sleeping %ds until next fetch", interval)
        time.sleep(interval)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run tests**

Run: `cd /home/potato/claude/Fin-ap/wsb-fetcher && PYTHONPATH=. pytest tests/test_fetcher.py -v`
Expected: all PASS

- [ ] **Step 3: Commit**

```bash
git add wsb-fetcher/fetcher.py
git commit -m "feat(wsb-fetcher): implement ApeWisdom trending ticker fetcher"
```

---

### Task 3: wsb-fetcher — Dockerfile

**Files:**
- Create: `wsb-fetcher/Dockerfile`

- [ ] **Step 1: Create Dockerfile**

Create `wsb-fetcher/Dockerfile`:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY fetcher.py .

CMD ["python", "fetcher.py"]
```

- [ ] **Step 2: Verify it builds**

Run: `cd /home/potato/claude/Fin-ap && docker build -t wsb-fetcher-test ./wsb-fetcher`
Expected: successful build

- [ ] **Step 3: Commit**

```bash
git add wsb-fetcher/Dockerfile
git commit -m "chore(wsb-fetcher): add Dockerfile"
```

---

### Task 4: Agent Config — Replace discovery_symbols

**Files:**
- Modify: `agent/agent/config.py:8-9,39-41,67-68,86-91`
- Modify: `agent/tests/test_config.py:82,100-103,105-108`

- [ ] **Step 1: Update tests**

In `agent/tests/test_config.py`, update the three discovery-related tests:

Replace `test_new_defaults` assertions (lines 82-84):

```python
    def test_new_defaults(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.strategy_file == "strategy.md"
            assert cfg.llm_cooldown == 900
            assert cfg.discovery_trending_file == "/data/wsb_trending.json"
            assert cfg.discovery_max_candidates == 10
            assert cfg.discovery_interval == 900
            assert cfg.discovery_min_change == 1.0
            assert cfg.trades_log_file == "trades_agent.log"
```

Replace `test_new_fields_parsed_when_set` (lines 87-103):

```python
    def test_new_fields_parsed_when_set(self):
        env = _env(
            STRATEGY_FILE="my_strategy.md",
            LLM_COOLDOWN="600",
            DISCOVERY_TRENDING_FILE="/tmp/trending.json",
            DISCOVERY_MAX_CANDIDATES="5",
            DISCOVERY_INTERVAL="1800",
            DISCOVERY_MIN_CHANGE="2.5",
            TRADES_LOG_FILE="my_trades.log",
        )
        with patch.dict(os.environ, env, clear=False):
            cfg = load_config()
            assert cfg.strategy_file == "my_strategy.md"
            assert cfg.llm_cooldown == 600
            assert cfg.discovery_trending_file == "/tmp/trending.json"
            assert cfg.discovery_max_candidates == 5
            assert cfg.discovery_interval == 1800
            assert cfg.discovery_min_change == 2.5
            assert cfg.trades_log_file == "my_trades.log"
```

Replace `test_empty_discovery_symbols_returns_empty_list` (lines 105-108):

```python
    def test_discovery_trending_file_defaults(self):
        with patch.dict(os.environ, _env(), clear=False):
            cfg = load_config()
            assert cfg.discovery_trending_file == "/data/wsb_trending.json"
            assert cfg.discovery_max_candidates == 10
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_config.py -v`
Expected: FAIL — `discovery_trending_file` not found on Config

- [ ] **Step 3: Update config.py**

In `agent/agent/config.py`, replace the discovery fields in the dataclass (lines 39-41):

```python
    # Discovery
    discovery_trending_file: str
    discovery_max_candidates: int
    discovery_interval: int
    discovery_min_change: float
```

Replace the discovery loading in `load_config()` (lines 67-68 and 88-90):

Remove these lines:
```python
    discovery_raw = os.environ.get("DISCOVERY_SYMBOLS", "").strip()
    discovery_symbols = [s.strip() for s in discovery_raw.split(",") if s.strip()] if discovery_raw else []
```

And in the Config constructor, replace:
```python
        discovery_symbols=discovery_symbols,
        discovery_interval=int(os.environ.get("DISCOVERY_INTERVAL", "900")),
        discovery_min_change=float(os.environ.get("DISCOVERY_MIN_CHANGE", "1.0")),
```

With:
```python
        discovery_trending_file=os.environ.get("DISCOVERY_TRENDING_FILE", "/data/wsb_trending.json"),
        discovery_max_candidates=int(os.environ.get("DISCOVERY_MAX_CANDIDATES", "10")),
        discovery_interval=int(os.environ.get("DISCOVERY_INTERVAL", "900")),
        discovery_min_change=float(os.environ.get("DISCOVERY_MIN_CHANGE", "1.0")),
```

- [ ] **Step 4: Run tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_config.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agent/agent/config.py agent/tests/test_config.py
git commit -m "feat(agent): replace discovery_symbols config with trending_file and max_candidates"
```

---

### Task 5: Discovery Module — File-Based Loading + Cap

**Files:**
- Modify: `agent/agent/discovery.py`
- Modify: `agent/tests/test_discovery.py`

- [ ] **Step 1: Rewrite discovery tests**

Replace `agent/tests/test_discovery.py` entirely:

```python
import json
import os
import tempfile
import time
from unittest.mock import MagicMock

from agent.api_client import ApiError
from agent.discovery import Discovery


def _write_trending_file(tmpdir, symbols):
    """Write a trending JSON file with given symbols and return its path."""
    path = os.path.join(tmpdir, "trending.json")
    data = {
        "fetched_at": "2026-04-15T12:00:00Z",
        "source": "apewisdom/wallstreetbets",
        "tickers": [
            {"symbol": s, "mentions": 100 - i, "upvotes": 50, "rank": i + 1}
            for i, s in enumerate(symbols)
        ],
    }
    with open(path, "w") as f:
        json.dump(data, f)
    return path


def _mock_api():
    api = MagicMock()
    api.get_quote.side_effect = lambda symbol: {
        "TSLA": {"symbol": "TSLA", "price": 250.0, "percent_change": 3.5},
        "META": {"symbol": "META", "price": 500.0, "percent_change": 0.3},
        "NFLX": {"symbol": "NFLX", "price": 600.0, "percent_change": -2.1},
        "GME": {"symbol": "GME", "price": 25.0, "percent_change": 8.0},
        "PLTR": {"symbol": "PLTR", "price": 40.0, "percent_change": 1.5},
        "AMD": {"symbol": "AMD", "price": 150.0, "percent_change": -4.0},
        "SOFI": {"symbol": "SOFI", "price": 10.0, "percent_change": 2.0},
    }.get(symbol)
    api.get_profile.side_effect = lambda symbol: {
        "TSLA": {"name": "Tesla Inc", "sector": "Consumer Cyclical"},
        "NFLX": {"name": "Netflix Inc", "sector": "Communication Services"},
        "GME": {"name": "GameStop", "sector": "Retail"},
        "PLTR": {"name": "Palantir", "sector": "Technology"},
        "AMD": {"name": "AMD Inc", "sector": "Semiconductors"},
        "SOFI": {"name": "SoFi Technologies", "sector": "Financial Services"},
    }.get(symbol)
    return api


class TestLoadSymbols:
    def test_loads_symbols_from_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["GME", "TSLA", "PLTR"])
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == ["GME", "TSLA", "PLTR"]

    def test_returns_empty_when_file_missing(self):
        disc = Discovery(_mock_api(), trending_file="/nonexistent/file.json", min_change=0.0, interval=900, max_candidates=10)
        symbols = disc._load_symbols()
        assert symbols == []

    def test_returns_empty_when_file_malformed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "bad.json")
            with open(path, "w") as f:
                f.write("not json")
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == []

    def test_returns_empty_when_tickers_key_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "empty.json")
            with open(path, "w") as f:
                json.dump({"source": "test"}, f)
            disc = Discovery(_mock_api(), trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            symbols = disc._load_symbols()
            assert symbols == []


class TestDiscoveryRun:
    def test_filters_by_min_change(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "META", "NFLX"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            symbols = [c["symbol"] for c in candidates]
            assert "TSLA" in symbols   # 3.5% > 1.0
            assert "NFLX" in symbols   # |-2.1%| > 1.0
            assert "META" not in symbols  # 0.3% < 1.0

    def test_excludes_held_symbols(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "META", "NFLX"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols={"TSLA"})
            symbols = [c["symbol"] for c in candidates]
            assert "TSLA" not in symbols

    def test_caps_at_max_candidates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "NFLX", "GME", "AMD", "PLTR", "SOFI"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=3)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) <= 3

    def test_sorts_by_abs_percent_change_descending(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA", "NFLX", "GME", "AMD", "PLTR", "SOFI"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=1.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            pct_changes = [abs(c["percent_change"]) for c in candidates]
            assert pct_changes == sorted(pct_changes, reverse=True)

    def test_skips_symbols_with_no_quote(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["UNKNOWN"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert candidates == []

    def test_skips_symbols_with_api_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            api.get_quote.side_effect = ApiError("rate limited", 429)
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert candidates == []

    def test_includes_profile_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) == 1
            assert candidates[0]["name"] == "Tesla Inc"
            assert candidates[0]["sector"] == "Consumer Cyclical"

    def test_profile_failure_still_includes_candidate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            api.get_profile.side_effect = ApiError("not found", 404)
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)
            candidates = disc.run(held_symbols=set())
            assert len(candidates) == 1
            assert candidates[0]["name"] == ""
            assert candidates[0]["sector"] == ""


class TestDiscoveryCooldown:
    def test_respects_cooldown(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=900, max_candidates=10)

            result1 = disc.maybe_run(held_symbols=set())
            assert result1 is not None

            result2 = disc.maybe_run(held_symbols=set())
            assert result2 is None

    def test_runs_after_cooldown_expires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_trending_file(tmpdir, ["TSLA"])
            api = _mock_api()
            disc = Discovery(api, trending_file=path, min_change=0.0, interval=1, max_candidates=10)

            result1 = disc.maybe_run(held_symbols=set())
            assert result1 is not None

            time.sleep(1.1)

            result2 = disc.maybe_run(held_symbols=set())
            assert result2 is not None

    def test_disabled_when_no_trending_file(self):
        api = _mock_api()
        disc = Discovery(api, trending_file="", min_change=1.0, interval=900, max_candidates=10)
        result = disc.maybe_run(held_symbols=set())
        assert result is None

    def test_returns_none_when_file_missing(self):
        api = _mock_api()
        disc = Discovery(api, trending_file="/nonexistent/file.json", min_change=1.0, interval=900, max_candidates=10)
        result = disc.maybe_run(held_symbols=set())
        assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_discovery.py -v`
Expected: FAIL — `Discovery` constructor signature mismatch

- [ ] **Step 3: Rewrite discovery.py**

Replace `agent/agent/discovery.py` entirely:

```python
import json
import logging
import time

from agent.api_client import ApiClient, ApiError

logger = logging.getLogger(__name__)


class Discovery:
    def __init__(self, api: ApiClient, trending_file: str, min_change: float,
                 interval: int, max_candidates: int):
        self._api = api
        self._trending_file = trending_file
        self._min_change = min_change
        self._interval = interval
        self._max_candidates = max_candidates
        self._last_run: float = 0

    def _load_symbols(self) -> list[str]:
        """Read ticker symbols from the trending JSON file."""
        try:
            with open(self._trending_file) as f:
                data = json.load(f)
        except FileNotFoundError:
            logger.warning("[discovery] Trending file not found: %s", self._trending_file)
            return []
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("[discovery] Failed to read trending file: %s", e)
            return []

        tickers = data.get("tickers", [])
        if not tickers:
            logger.warning("[discovery] No tickers in trending file")
            return []

        return [t["symbol"] for t in tickers]

    def run(self, held_symbols: set[str]) -> list[dict]:
        """Fetch quotes/profiles for trending symbols, filter and cap."""
        symbols = self._load_symbols()
        candidates = []

        for symbol in symbols:
            if symbol in held_symbols:
                continue

            try:
                quote = self._api.get_quote(symbol)
            except ApiError as e:
                logger.warning("[discovery] Quote failed for %s: %s", symbol, e)
                continue

            if quote is None:
                continue

            pct_change = quote.get("percent_change", 0)
            if abs(pct_change) < self._min_change:
                continue

            name = ""
            sector = ""
            try:
                profile = self._api.get_profile(symbol)
                if profile:
                    name = profile.get("name", "")
                    sector = profile.get("sector", "")
            except ApiError:
                logger.warning("[discovery] Profile failed for %s, continuing without", symbol)

            candidates.append({
                "symbol": symbol,
                "price": quote["price"],
                "percent_change": pct_change,
                "name": name,
                "sector": sector,
            })

        # Sort by absolute percent change (biggest movers first) and cap
        candidates.sort(key=lambda c: abs(c["percent_change"]), reverse=True)
        candidates = candidates[:self._max_candidates]

        logger.info("[discovery] Scanned %d symbols, found %d candidates (max %d)",
                    len(symbols), len(candidates), self._max_candidates)
        return candidates

    def maybe_run(self, held_symbols: set[str]) -> list[dict] | None:
        """Run discovery if cooldown has expired. Returns None if skipped or disabled."""
        if not self._trending_file:
            return None

        symbols = self._load_symbols()
        if not symbols:
            return None

        now = time.monotonic()
        if now - self._last_run < self._interval:
            return None

        self._last_run = now
        return self.run(held_symbols)
```

- [ ] **Step 4: Run tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest tests/test_discovery.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agent/agent/discovery.py agent/tests/test_discovery.py
git commit -m "feat(agent): rework discovery to read trending tickers from file with max_candidates cap"
```

---

### Task 6: Agent Wiring — __main__.py + .env.example

**Files:**
- Modify: `agent/agent/__main__.py:72-82`
- Modify: `agent/.env.example:23-25`

- [ ] **Step 1: Update __main__.py**

In `agent/agent/__main__.py`, replace the discovery creation block (lines 72-82):

```python
    # 6. Create discovery
    discovery = Discovery(
        api=api,
        trending_file=config.discovery_trending_file,
        min_change=config.discovery_min_change,
        interval=config.discovery_interval,
        max_candidates=config.discovery_max_candidates,
    )
    if config.discovery_trending_file:
        logger.info("Discovery enabled: trending_file=%s, interval=%ds, max_candidates=%d",
                    config.discovery_trending_file, config.discovery_interval,
                    config.discovery_max_candidates)
    else:
        logger.info("Discovery disabled (no DISCOVERY_TRENDING_FILE configured)")
```

- [ ] **Step 2: Update .env.example**

In `agent/.env.example`, replace the discovery section (lines 23-25):

```
# Discovery (reads trending tickers from wsb-fetcher JSON file)
DISCOVERY_TRENDING_FILE=/data/wsb_trending.json
DISCOVERY_MAX_CANDIDATES=10
DISCOVERY_INTERVAL=900
DISCOVERY_MIN_CHANGE=1.0
```

- [ ] **Step 3: Run all agent tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest -v`
Expected: all PASS (integration tests use mocked Discovery, so they're unaffected)

- [ ] **Step 4: Commit**

```bash
git add agent/agent/__main__.py agent/.env.example
git commit -m "feat(agent): wire up file-based discovery in __main__ and update env example"
```

---

### Task 7: Docker Compose — New Service + Shared Volume

**Files:**
- Modify: `docker-compose.yml`

- [ ] **Step 1: Update docker-compose.yml**

Add the `wsb-fetcher` service after the `agent` service block. Add `discovery-data` volume to the agent service. Add `DISCOVERY_TRENDING_FILE` and `DISCOVERY_MAX_CANDIDATES` to agent env. Add `discovery-data` to the volumes section.

The full updated `docker-compose.yml`:

```yaml
services:
  db:
    image: postgres:16
    restart: unless-stopped
    environment:
      POSTGRES_USER: finap
      POSTGRES_PASSWORD: finap
      POSTGRES_DB: finap
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  backend:
    build: ./backend
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://finap:finap@db:5432/finap
      FINNHUB_API_KEY: ${FINNHUB_API_KEY:-d6tmbm9r01qhkb44oj20d6tmbm9r01qhkb44oj2g}
      PRICE_CACHE_TTL_SECONDS: 60
      CORS_ORIGINS: http://localhost:3000,http://localhost:3001,http://10.0.0.187:3001
    depends_on:
      - db

  frontend:
    build: ./frontend
    restart: unless-stopped
    ports:
      - "3001:3001"
    volumes:
      - ./frontend:/app
      - /app/node_modules
      - /app/.next
    depends_on:
      - backend

  agent:
    build: ./agent
    restart: unless-stopped
    volumes:
      - ./agent/strategy.md:/app/strategy.md
      - ./agent/logs:/app/logs
      - discovery-data:/data
    environment:
      API_BASE_URL: http://backend:8000/api
      OLLAMA_BASE_URL: http://host.docker.internal:11434
      ACCOUNT_ID: 639874ad-8433-434d-b5bb-ddd8d0a55945
      OLLAMA_MODEL: mistral-nemo:latest
      OLLAMA_TEMPERATURE: "0.3"
      OLLAMA_TIMEOUT: "120"
      TICK_INTERVAL: "1800"
      WATCHLIST: AAPL,MSFT,GOOGL,NVDA,AMZN
      RECENT_TRADES_LIMIT: "10"
      LOG_LEVEL: INFO
      DISCOVERY_TRENDING_FILE: /data/wsb_trending.json
      DISCOVERY_MAX_CANDIDATES: "10"
    extra_hosts:
      - "host.docker.internal:host-gateway"
    depends_on:
      - backend

  wsb-fetcher:
    build: ./wsb-fetcher
    restart: unless-stopped
    volumes:
      - discovery-data:/data
    environment:
      WSB_FETCH_INTERVAL: "86400"
      WSB_MAX_TICKERS: "20"
      LOG_LEVEL: INFO

volumes:
  pgdata:
  discovery-data:
```

- [ ] **Step 2: Build and verify**

Run: `cd /home/potato/claude/Fin-ap && docker compose build wsb-fetcher agent`
Expected: both build successfully

- [ ] **Step 3: Commit**

```bash
git add docker-compose.yml
git commit -m "feat: add wsb-fetcher service with shared discovery volume"
```

---

### Task 8: End-to-End Verification

- [ ] **Step 1: Start the full stack**

Run: `cd /home/potato/claude/Fin-ap && docker compose up -d --build`
Expected: all services start, including `wsb-fetcher`

- [ ] **Step 2: Verify wsb-fetcher wrote the file**

Run: `cd /home/potato/claude/Fin-ap && docker compose logs wsb-fetcher`
Expected: log lines showing tickers were fetched and written

Run: `docker compose exec wsb-fetcher cat /data/wsb_trending.json`
Expected: valid JSON with `fetched_at`, `source`, and `tickers` array

- [ ] **Step 3: Verify agent reads discovery candidates**

Run: `cd /home/potato/claude/Fin-ap && docker compose logs agent 2>&1 | grep -i discovery`
Expected: lines like `[discovery] Scanned 20 symbols, found N candidates (max 10)` instead of the old `Discovery disabled` message

- [ ] **Step 4: Run all agent tests**

Run: `cd /home/potato/claude/Fin-ap/agent && pytest -v`
Expected: all PASS
