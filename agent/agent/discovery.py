import logging
import time

from agent.api_client import ApiClient, ApiError

logger = logging.getLogger(__name__)


class Discovery:
    def __init__(self, api: ApiClient, symbols: list[str], min_change: float, interval: int):
        self._api = api
        self._symbols = symbols
        self._min_change = min_change
        self._interval = interval
        self._last_run: float = 0

    def run(self, held_symbols: set[str]) -> list[dict]:
        """Fetch quotes/profiles for discovery symbols, filter by min daily change."""
        candidates = []

        for symbol in self._symbols:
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

            # Fetch profile (optional enrichment)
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

        logger.info("[discovery] Scanned %d symbols, found %d candidates",
                    len(self._symbols), len(candidates))
        return candidates

    def maybe_run(self, held_symbols: set[str]) -> list[dict] | None:
        """Run discovery if cooldown has expired. Returns None if skipped."""
        if not self._symbols:
            return None

        now = time.monotonic()
        if now - self._last_run < self._interval:
            return None

        self._last_run = now
        return self.run(held_symbols)
