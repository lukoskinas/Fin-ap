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
