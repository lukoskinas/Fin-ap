# agent/agent/__main__.py
import logging
import sys

from agent.api_client import ApiClient, ApiError
from agent.config import load_config
from agent.loop import run_loop
from agent.ollama_client import OllamaClient, OllamaError
from agent.trader import Trader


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
    logger.info("Model: %s | Tick interval: %ds | Watchlist: %s",
                 config.ollama_model, config.tick_interval, ",".join(config.watchlist))

    # 3. Verify API connectivity
    api = ApiClient(config.api_base_url, config.account_id)
    try:
        summary = api.get_account_summary()
        logger.info("Account verified: %s (balance: $%.2f)", config.account_id, summary["balance"])
    except ApiError as e:
        logger.error("Cannot reach backend API or account not found: %s", e)
        sys.exit(1)

    # 4. Verify Ollama connectivity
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

    # 5. Create trader and run first tick immediately
    trader = Trader(api, llm, config)
    logger.info("Running first tick immediately...")
    try:
        result = trader.tick()
        logger.info("First tick: %d proposed, %d executed, %d failed",
                     result["proposed"], result["executed"], result["failed"])
    except Exception:
        logger.exception("First tick failed, entering loop anyway")

    # 6. Enter tick loop
    logger.info("Entering tick loop (interval: %ds)", config.tick_interval)
    run_loop(trader, config.tick_interval)


if __name__ == "__main__":
    main()
