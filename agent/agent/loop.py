import logging
import time

from agent.trader import Trader

logger = logging.getLogger(__name__)


def run_loop(trader: Trader, tick_interval: int, llm_cooldown: int):
    """Run the agent loop. poll() runs every tick, think() runs on LLM cooldown."""
    tick_number = 2  # __main__ already runs tick 1
    last_think_time = time.monotonic()  # first think already happened in __main__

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

        now = time.monotonic()
        if now - last_think_time >= llm_cooldown:
            logger.info("[tick:%d] LLM cooldown expired, running think()", tick_number)
            try:
                result = trader.think()
                logger.info("[tick:%d] Think: %d proposed, %d executed, %d failed",
                            tick_number, result["proposed"], result["executed"], result["failed"])
            except Exception:
                logger.exception("[tick:%d] Think failed", tick_number)
            last_think_time = time.monotonic()
        else:
            remaining = llm_cooldown - (now - last_think_time)
            logger.info("[tick:%d] LLM cooldown: %.0fs remaining", tick_number, remaining)

        tick_number += 1
