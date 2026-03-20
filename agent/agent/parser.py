import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MAX_QUANTITY = 10_000
VALID_SIDES = {"BUY", "SELL"}


@dataclass(frozen=True)
class TradeProposal:
    side: str
    symbol: str
    quantity: int


def _extract_trade_list(data) -> list | None:
    """Extract a list of trade dicts from various JSON shapes."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        # {"trades": [...]} or any single-key wrapper
        if len(data) == 1:
            val = next(iter(data.values()))
            if isinstance(val, list):
                return val
        # Try "trades" key specifically even if there are other keys
        if "trades" in data and isinstance(data["trades"], list):
            return data["trades"]
    return None


def parse_trades(data, valid_symbols: set[str]) -> list[TradeProposal]:
    trade_list = _extract_trade_list(data)
    if trade_list is None:
        logger.warning("[parse] Could not extract trade list from response: %s", type(data).__name__)
        return []

    proposals = []
    for i, item in enumerate(trade_list):
        if not isinstance(item, dict):
            logger.warning("[parse] Trade %d is not a dict: %s", i, type(item).__name__)
            continue

        side = item.get("side")
        symbol = item.get("symbol")
        quantity_raw = item.get("quantity")

        # Validate side
        if side not in VALID_SIDES:
            logger.warning("[parse] Trade %d rejected: invalid side '%s'", i, side)
            continue

        # Validate symbol
        if not isinstance(symbol, str) or symbol not in valid_symbols:
            logger.warning("[parse] Trade %d rejected: unknown symbol '%s'", i, symbol)
            continue

        # Validate quantity
        if quantity_raw is None:
            logger.warning("[parse] Trade %d rejected: missing quantity", i)
            continue
        try:
            quantity = int(quantity_raw)
        except (TypeError, ValueError):
            logger.warning("[parse] Trade %d rejected: invalid quantity '%s'", i, quantity_raw)
            continue
        if quantity <= 0 or quantity > MAX_QUANTITY:
            logger.warning("[parse] Trade %d rejected: quantity %d out of range (1-%d)", i, quantity, MAX_QUANTITY)
            continue

        proposals.append(TradeProposal(side=side, symbol=symbol, quantity=quantity))

    return proposals
