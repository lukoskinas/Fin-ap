import logging

from agent.api_client import ApiClient, ApiError
from agent.guardrails import GuardrailContext, validate
from agent.ollama_client import OllamaClient, OllamaError
from agent.parser import parse_trades
from agent.prompt_builder import build_trading_prompt

logger = logging.getLogger(__name__)


class Trader:
    def __init__(self, api: ApiClient, llm: OllamaClient, config):
        self._api = api
        self._llm = llm
        self._config = config

    def tick(self) -> dict:
        # 1. Fetch state
        summary = self._api.get_account_summary()
        portfolio = self._api.get_portfolio()
        holdings = portfolio["holdings"]
        recent_trades = self._api.get_recent_trades(limit=self._config.recent_trades_limit)

        held_symbols = {h["symbol"] for h in holdings}
        logger.info("[fetch] Portfolio: %s cash, %d holdings, P&L %+.1f%%",
                     f"${summary['balance']:,.2f}", len(holdings), summary["total_pnl_percent"])

        # 2. Fetch watchlist quotes (skip symbols already in holdings)
        watchlist_quotes = {}
        quotes_map = {}

        # Add held symbols' prices to quotes map
        for h in holdings:
            quotes_map[h["symbol"]] = h["current_price"]

        # Fetch quotes for watchlist symbols not in holdings
        for symbol in self._config.watchlist:
            if symbol in held_symbols:
                continue
            try:
                quote = self._api.get_quote(symbol)
                if quote:
                    watchlist_quotes[symbol] = {
                        "price": quote["price"],
                        "percent_change": quote.get("percent_change", 0),
                    }
                    quotes_map[symbol] = quote["price"]
            except ApiError as e:
                logger.warning("[fetch] Failed to get quote for %s: %s", symbol, e)

        logger.info("[fetch] Quotes: %s",
                     " ".join(f"{s}=${p:.2f}" for s, p in quotes_map.items()))

        # 3. Build prompt
        prompt = build_trading_prompt(summary, holdings, watchlist_quotes, recent_trades)

        # 4. Call LLM
        try:
            response_data = self._llm.chat(prompt)
        except OllamaError as e:
            logger.error("[ollama] LLM call failed: %s", e)
            return {"proposed": 0, "executed": 0, "failed": 0, "skipped": True}

        # 5. Parse response
        valid_symbols = held_symbols | set(self._config.watchlist)
        proposals = parse_trades(response_data, valid_symbols)
        logger.info("[parse] Parsed %d trade proposals", len(proposals))

        # 6. Validate guardrails and execute
        context = GuardrailContext(
            balance=summary["balance"],
            holdings=holdings,
            recent_trades=recent_trades,
            quotes=quotes_map,
        )

        executed = 0
        failed = 0
        for proposal in proposals:
            logger.info("[trade] PROPOSAL: %s %s x%d", proposal.side, proposal.symbol, proposal.quantity)

            result = validate(proposal, context, self._config)
            if not result.approved:
                logger.info("[guardrails] %s %s x%d -> REJECTED: %s",
                             proposal.side, proposal.symbol, proposal.quantity, result.reason)
                continue

            logger.info("[guardrails] %s %s x%d -> APPROVED",
                         proposal.side, proposal.symbol, proposal.quantity)

            try:
                trade_result = self._api.place_trade(proposal.side, proposal.symbol, proposal.quantity)
                logger.info("[execute] %s %s x%d @ $%.2f -> SUCCESS",
                             proposal.side, proposal.symbol, proposal.quantity,
                             trade_result["price_per_share"])
                executed += 1
            except ApiError as e:
                logger.error("[execute] %s %s x%d -> FAILED: %s",
                              proposal.side, proposal.symbol, proposal.quantity, e)
                failed += 1

        return {"proposed": len(proposals), "executed": executed, "failed": failed}
