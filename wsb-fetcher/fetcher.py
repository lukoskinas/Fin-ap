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
