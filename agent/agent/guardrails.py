import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from agent.parser import TradeProposal

logger = logging.getLogger(__name__)


@dataclass
class GuardrailResult:
    approved: bool
    reason: str | None = None


@dataclass
class GuardrailContext:
    balance: float
    holdings: list[dict]
    recent_trades: list[dict]
    quotes: dict[str, float]


def _check_max_trade_value(proposal, context, max_value):
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    trade_value = price * proposal.quantity
    if trade_value > max_value:
        return GuardrailResult(
            approved=False,
            reason=f"Trade value ${trade_value:,.2f} exceeds max ${max_value:,.2f}",
        )
    return GuardrailResult(approved=True)


def _check_max_trades_per_day(proposal, context, max_trades):
    now = datetime.now(timezone.utc)
    today_trades = 0
    for t in context.recent_trades:
        created = t.get("created_at", "")
        if isinstance(created, str) and created[:10] == now.strftime("%Y-%m-%d"):
            today_trades += 1
    if today_trades >= max_trades:
        return GuardrailResult(
            approved=False,
            reason=f"Already {today_trades} trades today, max is {max_trades}",
        )
    return GuardrailResult(approved=True)


def _check_max_position_percent(proposal, context, max_percent):
    if proposal.side == "SELL":
        return GuardrailResult(approved=True)
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    # Current position value
    current_qty = 0
    for h in context.holdings:
        if h["symbol"] == proposal.symbol:
            current_qty = h["quantity"]
            break
    new_qty = current_qty + proposal.quantity
    position_value = new_qty * price
    total_portfolio = context.balance + sum(
        h["quantity"] * context.quotes.get(h["symbol"], 0) for h in context.holdings
    )
    if total_portfolio <= 0:
        return GuardrailResult(approved=True)
    position_pct = (position_value / total_portfolio) * 100
    if position_pct > max_percent:
        return GuardrailResult(
            approved=False,
            reason=f"Position {proposal.symbol} would be {position_pct:.1f}% of portfolio, max is {max_percent:.1f}%",
        )
    return GuardrailResult(approved=True)


def _check_min_cash_reserve(proposal, context, min_percent):
    if proposal.side == "SELL":
        return GuardrailResult(approved=True)
    price = context.quotes.get(proposal.symbol)
    if price is None:
        return GuardrailResult(approved=False, reason=f"No price available for {proposal.symbol}")
    trade_cost = price * proposal.quantity
    remaining_cash = context.balance - trade_cost
    total_portfolio = context.balance + sum(
        h["quantity"] * context.quotes.get(h["symbol"], 0) for h in context.holdings
    )
    if total_portfolio <= 0:
        return GuardrailResult(approved=True)
    cash_pct = (remaining_cash / total_portfolio) * 100
    if cash_pct < min_percent:
        return GuardrailResult(
            approved=False,
            reason=f"Cash would drop to {cash_pct:.1f}% of portfolio, min is {min_percent:.1f}%",
        )
    return GuardrailResult(approved=True)


def _check_max_positions(proposal, context, max_positions):
    if proposal.side == "SELL":
        return GuardrailResult(approved=True)
    existing_symbols = {h["symbol"] for h in context.holdings}
    if proposal.symbol in existing_symbols:
        return GuardrailResult(approved=True)
    if len(existing_symbols) >= max_positions:
        return GuardrailResult(
            approved=False,
            reason=f"Already at max positions ({len(existing_symbols)}/{max_positions}); sell an existing position first",
        )
    return GuardrailResult(approved=True)


def _check_cooldown(proposal, context, cooldown_seconds):
    now = datetime.now(timezone.utc)
    for t in context.recent_trades:
        if t.get("symbol") != proposal.symbol:
            continue
        created = t.get("created_at", "")
        if isinstance(created, str):
            try:
                trade_time = datetime.fromisoformat(created.replace("Z", "+00:00"))
                elapsed = (now - trade_time).total_seconds()
                if elapsed < cooldown_seconds:
                    return GuardrailResult(
                        approved=False,
                        reason=f"Cooldown: last {proposal.symbol} trade was {elapsed:.0f}s ago, min is {cooldown_seconds}s",
                    )
            except ValueError:
                continue
    return GuardrailResult(approved=True)


def validate(proposal: TradeProposal, context: GuardrailContext, config) -> GuardrailResult:
    checks = []

    if config.max_positions > 0:
        checks.append(("max_positions", lambda p, c: _check_max_positions(p, c, config.max_positions)))
    if config.max_trade_value is not None:
        checks.append(("max_trade_value", lambda p, c: _check_max_trade_value(p, c, config.max_trade_value)))
    if config.max_trades_per_day is not None:
        checks.append(("max_trades_per_day", lambda p, c: _check_max_trades_per_day(p, c, config.max_trades_per_day)))
    if config.max_position_percent is not None:
        checks.append(("max_position_percent", lambda p, c: _check_max_position_percent(p, c, config.max_position_percent)))
    if config.min_cash_reserve_percent is not None:
        checks.append(("min_cash_reserve", lambda p, c: _check_min_cash_reserve(p, c, config.min_cash_reserve_percent)))
    if config.trade_cooldown_seconds is not None:
        checks.append(("cooldown", lambda p, c: _check_cooldown(p, c, config.trade_cooldown_seconds)))

    for name, check in checks:
        try:
            result = check(proposal, context)
            if not result.approved:
                logger.info("[guardrails] %s %s x%d -> REJECTED (%s): %s",
                            proposal.side, proposal.symbol, proposal.quantity, name, result.reason)
                return result
        except Exception as e:
            logger.error("[guardrails] Check '%s' raised exception: %s", name, e)
            return GuardrailResult(approved=False, reason=f"Guardrail '{name}' error: {e}")

    return GuardrailResult(approved=True)
