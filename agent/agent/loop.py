# agent/agent/loop.py
import logging
import time

from agent.trader import Trader

logger = logging.getLogger(__name__)


def run_loop(trader: Trader, tick_interval: int, start_tick: int = 2):
    """Run the trading loop. Sleeps first since __main__ already runs tick 1."""
    tick_number = start_tick

    while True:
        logger.info("[loop] Next tick in %ds", tick_interval)
        time.sleep(tick_interval)

        logger.info("[tick:%d] Starting tick", tick_number)
        try:
            result = trader.tick()
            logger.info(
                "[tick:%d] Completed: %d proposed, %d executed, %d failed",
                tick_number, result["proposed"], result["executed"], result["failed"],
            )
        except Exception:
            logger.exception("[tick:%d] Tick failed with unhandled exception", tick_number)

        tick_number += 1
