import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MAX_QUANTITY = 10_000
MAX_AMOUNT = 1_000_000
VALID_SIDES = {"BUY", "SELL"}


@dataclass(frozen=True)
class TradeProposal:
    side: str
    symbol: str
    quantity: float | None = None
    amount: float | None = None

    def __post_init__(self):
        if (self.quantity is None) == (self.amount is None):
            raise ValueError("Exactly one of quantity or amount must be set")

    def resolve(self, price: float) -> "TradeProposal":
        """Return a proposal with quantity always set (computed from amount/price if needed)."""
        if self.quantity is not None:
            return self
        resolved_qty = self.amount / price
        return TradeProposal(side=self.side, symbol=self.symbol, quantity=resolved_qty)


def _extract_trade_list(data) -> list | None:
    """Extract a list of trade dicts from various JSON shapes."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if len(data) == 1:
            val = next(iter(data.values()))
            if isinstance(val, list):
                return val
        if "trades" in data and isinstance(data["trades"], list):
            return data["trades"]
    return None


def _parse_single_trade(i: int, item: dict, valid_symbols: set[str]) -> TradeProposal | None:
    if not isinstance(item, dict):
        logger.warning("[parse] Trade %d is not a dict: %s", i, type(item).__name__)
        return None

    side = item.get("side")
    symbol = item.get("symbol")
    quantity_raw = item.get("quantity")
    amount_raw = item.get("amount")

    # Validate side
    if side not in VALID_SIDES:
        logger.warning("[parse] Trade %d rejected: invalid side '%s'", i, side)
        return None

    # Validate symbol
    if not isinstance(symbol, str) or symbol not in valid_symbols:
        logger.warning("[parse] Trade %d rejected: unknown symbol '%s'", i, symbol)
        return None

    # Must have exactly one of quantity or amount
    has_quantity = quantity_raw is not None
    has_amount = amount_raw is not None

    if has_quantity == has_amount:
        logger.warning("[parse] Trade %d rejected: must have exactly one of quantity or amount", i)
        return None

    if has_quantity:
        try:
            quantity = float(quantity_raw)
        except (TypeError, ValueError):
            logger.warning("[parse] Trade %d rejected: invalid quantity '%s'", i, quantity_raw)
            return None
        if quantity <= 0 or quantity > MAX_QUANTITY:
            logger.warning("[parse] Trade %d rejected: quantity %.2f out of range", i, quantity)
            return None
        return TradeProposal(side=side, symbol=symbol, quantity=quantity)

    # amount path
    try:
        amount = float(amount_raw)
    except (TypeError, ValueError):
        logger.warning("[parse] Trade %d rejected: invalid amount '%s'", i, amount_raw)
        return None
    if amount <= 0 or amount > MAX_AMOUNT:
        logger.warning("[parse] Trade %d rejected: amount %.2f out of range", i, amount)
        return None
    return TradeProposal(side=side, symbol=symbol, amount=amount)


def parse_trades(data, valid_symbols: set[str]) -> list[TradeProposal]:
    trade_list = _extract_trade_list(data)
    if trade_list is None:
        logger.warning("[parse] Could not extract trade list from response: %s", type(data).__name__)
        return []

    proposals = []
    for i, item in enumerate(trade_list):
        proposal = _parse_single_trade(i, item, valid_symbols)
        if proposal is not None:
            proposals.append(proposal)
    return proposals


def parse_response(data, valid_symbols: set[str]) -> tuple[str, list[TradeProposal]]:
    """Parse full LLM response: extract reasoning + trade proposals."""
    reasoning = ""
    if isinstance(data, dict):
        raw_reasoning = data.get("reasoning")
        if isinstance(raw_reasoning, str):
            reasoning = raw_reasoning

    proposals = parse_trades(data, valid_symbols)
    return reasoning, proposals
