import logging
import math
import time
from datetime import datetime, timezone

from agent.api_client import ApiError
from agent.trader import Trader

logger = logging.getLogger(__name__)


def _remaining_opportunities(next_close_iso: str | None, llm_cooldown: int) -> int | None:
    if not next_close_iso:
        return None
    next_close = datetime.fromisoformat(next_close_iso)
    seconds_left = (next_close - datetime.now(timezone.utc)).total_seconds()
    return max(0, math.ceil(seconds_left / llm_cooldown))


def run_loop(trader: Trader, tick_interval: int, llm_cooldown: int):
    """Run the agent loop. poll() runs every tick, think() runs on LLM cooldown when market is open."""
    tick_number = 2  # __main__ already runs tick 1
    last_think_time = time.monotonic() - llm_cooldown  # ensure think fires on first eligible tick

    while True:
        logger.info("[loop] Next poll in %ds", tick_interval)
        time.sleep(tick_interval)

        logger.info("[tick:%d] Polling", tick_number)
        try:
            trader.poll()
        except Exception:
            logger.exception("[tick:%d] Poll failed", tick_number)
            tick_number += 1
            continue

        # Market status gate
        try:
            market = trader._api.get_market_status()
        except ApiError:
            logger.warning("[tick:%d] Market status check failed, assuming open", tick_number)
            market = {"is_open": True, "next_close": None}

        if not market["is_open"]:
            logger.info("[tick:%d] Market closed, skipping think()", tick_number)
            tick_number += 1
            continue

        now = time.monotonic()
        if now - last_think_time >= llm_cooldown:
            remaining = _remaining_opportunities(market.get("next_close"), llm_cooldown)
            logger.info("[tick:%d] LLM cooldown expired, running think() (~%s opportunities left)",
                        tick_number, remaining if remaining is not None else "?")
            try:
                result = trader.think(remaining_opportunities=remaining)
                logger.info("[tick:%d] Think: %d proposed, %d executed, %d failed",
                            tick_number, result["proposed"], result["executed"], result["failed"])
            except Exception:
                logger.exception("[tick:%d] Think failed", tick_number)
            last_think_time = time.monotonic()
        else:
            remaining_cooldown = llm_cooldown - (now - last_think_time)
            logger.info("[tick:%d] LLM cooldown: %.0fs remaining", tick_number, remaining_cooldown)

        tick_number += 1
