import logging
import sys

from agent.api_client import ApiClient, ApiError
from agent.config import load_config
from agent.discovery import Discovery
from agent.loop import run_loop, _remaining_opportunities
from agent.ollama_client import OllamaClient, OllamaError
from agent.trader import Trader


def _load_strategy(path: str) -> str:
    """Load strategy text from file. Returns empty string if file not found."""
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


def main():
    # 1. Load config
    try:
        config = load_config()
    except ValueError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        sys.exit(1)

    # 2. Set up logging
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-5s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logger = logging.getLogger(__name__)
    logger.info("LLM Trading Agent starting")
    logger.info("Model: %s | Poll interval: %ds | LLM cooldown: %ds | Watchlist: %s",
                config.ollama_model, config.tick_interval, config.llm_cooldown,
                ",".join(config.watchlist))

    # 3. Load strategy
    strategy_text = _load_strategy(config.strategy_file)
    if strategy_text:
        logger.info("Strategy loaded from %s (%d chars)", config.strategy_file, len(strategy_text))
    else:
        logger.info("No strategy file found at %s, using default persona", config.strategy_file)

    # 4. Verify API connectivity
    api = ApiClient(config.api_base_url, config.account_id)
    try:
        summary = api.get_account_summary()
        logger.info("Account verified: %s (balance: $%.2f)", config.account_id, summary["balance"])
    except ApiError as e:
        logger.error("Cannot reach backend API or account not found: %s", e)
        sys.exit(1)

    # 5. Verify Ollama connectivity
    llm = OllamaClient(
        model=config.ollama_model,
        base_url=config.ollama_base_url,
        temperature=config.ollama_temperature,
        timeout=config.ollama_timeout,
    )
    try:
        llm.verify_connection()
        logger.info("Ollama verified: model '%s' available", config.ollama_model)
    except OllamaError as e:
        logger.error("Cannot connect to Ollama or model not found: %s", e)
        sys.exit(1)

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

    # 7. Create trader and run first tick immediately
    trader = Trader(api, llm, config, strategy_text=strategy_text, discovery=discovery)
    logger.info("Running first tick (poll + think)...")
    market = {"is_open": True, "next_close": None}  # fail-open default
    try:
        trader.poll()

        try:
            market = api.get_market_status()
        except ApiError:
            logger.warning("Market status check failed on first tick, assuming open")
            market = {"is_open": True, "next_close": None}

        if market["is_open"]:
            remaining = _remaining_opportunities(market.get("next_close"), config.llm_cooldown)
            result = trader.think(remaining_opportunities=remaining)
            logger.info("First tick: %d proposed, %d executed, %d failed",
                        result["proposed"], result["executed"], result["failed"])
        else:
            logger.info("Market closed on first tick, skipping think()")
    except Exception:
        logger.exception("First tick failed, entering loop anyway")

    # 8. Enter loop
    logger.info("Entering loop (poll every %ds, LLM every %ds)",
                config.tick_interval, config.llm_cooldown)
    run_loop(trader, config.tick_interval, config.llm_cooldown, ran_first_think=market["is_open"])


if __name__ == "__main__":
    main()
