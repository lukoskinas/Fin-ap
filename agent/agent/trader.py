import logging
from datetime import datetime, timezone

from agent.api_client import ApiClient, ApiError
from agent.discovery import Discovery
from agent.guardrails import GuardrailContext, validate
from agent.ollama_client import OllamaClient, OllamaError
from agent.parser import parse_response
from agent.prompt_builder import build_system_prompt, build_user_prompt
from agent.tick_log import write_tick_entry

logger = logging.getLogger(__name__)


class Trader:
    def __init__(self, api: ApiClient, llm: OllamaClient, config,
                 strategy_text: str, discovery: Discovery):
        self._api = api
        self._llm = llm
        self._config = config
        self._strategy_text = strategy_text
        self._discovery = discovery

        # State populated by poll()
        self._summary: dict | None = None
        self._holdings: list[dict] = []
        self._recent_trades: list[dict] = []
        self._watchlist_quotes: dict[str, dict] = {}
        self._quotes_map: dict[str, float] = {}
        self._discovery_candidates: list[dict] | None = None
        self._polled = False

    def poll(self):
        """Fast cycle: fetch account state, quotes, and optionally run discovery."""
        self._summary = self._api.get_account_summary()
        portfolio = self._api.get_portfolio()
        self._holdings = portfolio["holdings"]
        self._recent_trades = self._api.get_recent_trades(limit=self._config.recent_trades_limit)

        held_symbols = {h["symbol"] for h in self._holdings}
        logger.info("[poll] Portfolio: %s cash, %d holdings, P&L %+.1f%%",
                    f"${self._summary['balance']:,.2f}", len(self._holdings),
                    self._summary["total_pnl_percent"])

        # Build quotes map from holdings
        self._quotes_map = {}
        for h in self._holdings:
            self._quotes_map[h["symbol"]] = h["current_price"]

        # Fetch watchlist quotes
        self._watchlist_quotes = {}
        for symbol in self._config.watchlist:
            if symbol in held_symbols:
                continue
            try:
                quote = self._api.get_quote(symbol)
                if quote:
                    self._watchlist_quotes[symbol] = {
                        "price": quote["price"],
                        "percent_change": quote.get("percent_change", 0),
                    }
                    self._quotes_map[symbol] = quote["price"]
            except ApiError as e:
                logger.warning("[poll] Quote failed for %s: %s", symbol, e)

        # Discovery
        candidates = self._discovery.maybe_run(held_symbols=held_symbols)
        if candidates is not None:
            self._discovery_candidates = candidates
            for c in candidates:
                self._quotes_map[c["symbol"]] = c["price"]
            logger.info("[poll] Discovery found %d candidates", len(candidates))

        logger.info("[poll] Quotes: %s",
                    " ".join(f"{s}=${p:.2f}" for s, p in self._quotes_map.items()))
        self._polled = True

    def think(self, remaining_opportunities: int | None = None) -> dict:
        """Slow cycle: build prompt, call LLM, validate, execute trades."""
        if not self._polled:
            raise RuntimeError("Must call poll() before think()")

        # Build prompt
        system_prompt = build_system_prompt(self._strategy_text, max_positions=self._config.max_positions)
        user_prompt = build_user_prompt(
            self._summary,
            self._holdings,
            self._watchlist_quotes,
            self._recent_trades,
            discovery=self._discovery_candidates,
            max_positions=self._config.max_positions,
            market_status="OPEN",
            remaining_opportunities=remaining_opportunities,
        )

        # Call LLM
        try:
            response_data = self._llm.chat(user_prompt, system=system_prompt)
        except OllamaError as e:
            logger.error("[think] LLM call failed: %s", e)
            return {"proposed": 0, "executed": 0, "failed": 0, "skipped": True}

        # Parse response
        held_symbols = {h["symbol"] for h in self._holdings}
        discovery_symbols = {c["symbol"] for c in (self._discovery_candidates or [])}
        valid_symbols = held_symbols | set(self._config.watchlist) | discovery_symbols

        reasoning, proposals = parse_response(response_data, valid_symbols)
        logger.info("[think] Reasoning: %s", reasoning[:200] if reasoning else "(none)")
        logger.info("[think] Parsed %d trade proposals", len(proposals))

        # Validate and execute
        context = GuardrailContext(
            balance=self._summary["balance"],
            holdings=self._holdings,
            recent_trades=self._recent_trades,
            quotes=self._quotes_map,
        )

        executed_log = []
        rejected_log = []
        failed_log = []

        for proposal in proposals:
            # Resolve amount-based proposals to quantity for guardrails
            price = self._quotes_map.get(proposal.symbol)
            if price is None:
                logger.warning("[think] No price for %s, skipping", proposal.symbol)
                rejected_log.append({"side": proposal.side, "symbol": proposal.symbol,
                                     "reason": "No price available"})
                continue

            resolved = proposal.resolve(price)
            log_entry = {"side": proposal.side, "symbol": proposal.symbol}
            if proposal.amount is not None:
                log_entry["amount"] = proposal.amount
            else:
                log_entry["quantity"] = proposal.quantity

            logger.info("[think] PROPOSAL: %s %s (qty=%.2f)",
                        proposal.side, proposal.symbol, resolved.quantity)

            result = validate(resolved, context, self._config)
            if not result.approved:
                logger.info("[think] %s %s -> REJECTED: %s",
                            proposal.side, proposal.symbol, result.reason)
                rejected_log.append({**log_entry, "reason": result.reason})
                continue

            logger.info("[think] %s %s -> APPROVED", proposal.side, proposal.symbol)

            try:
                if proposal.amount is not None:
                    trade_result = self._api.place_trade(proposal.side, proposal.symbol,
                                                         amount=proposal.amount)
                else:
                    trade_result = self._api.place_trade(proposal.side, proposal.symbol,
                                                         quantity=proposal.quantity)
                logger.info("[think] %s %s @ $%.2f -> SUCCESS",
                            proposal.side, proposal.symbol, trade_result["price_per_share"])
                exec_entry = {**log_entry, "price": trade_result["price_per_share"]}
                if proposal.amount is not None:
                    exec_entry["quantity_filled"] = trade_result.get("quantity", resolved.quantity)
                executed_log.append(exec_entry)
            except ApiError as e:
                logger.error("[think] %s %s -> FAILED: %s", proposal.side, proposal.symbol, e)
                failed_log.append({**log_entry, "error": str(e)})

        # Write tick log
        tick_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reasoning": reasoning,
            "proposals": [
                {"side": p.side, "symbol": p.symbol,
                 **({"amount": p.amount} if p.amount is not None else {"quantity": p.quantity})}
                for p in proposals
            ],
            "executed": executed_log,
            "rejected": rejected_log,
            "failed": failed_log,
            "portfolio_snapshot": {
                "cash": self._summary["balance"],
                "total_value": self._summary.get("portfolio_value", 0) + self._summary["balance"],
                "total_pnl_percent": self._summary["total_pnl_percent"],
            },
        }
        write_tick_entry(self._config.trades_log_file, tick_entry)

        # Clear discovery candidates after they've been acted on
        self._discovery_candidates = None

        return {
            "proposed": len(proposals),
            "executed": len(executed_log),
            "failed": len(failed_log),
        }
