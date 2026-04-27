import logging

logger = logging.getLogger(__name__)

DEFAULT_STRATEGY = """You are a patient, disciplined paper-trading agent. Your primary goal is \
capital preservation and steady growth. Analyze the market data carefully — most of the time, \
the best move is NO move. Only trade when the data gives you a clear, compelling reason."""


def _fmt_currency(value: float) -> str:
    return f"${value:,.2f}"


def _fmt_percent(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_system_prompt(strategy_text: str, max_positions: int = 10) -> str:
    strategy = strategy_text.strip() if strategy_text.strip() else DEFAULT_STRATEGY

    lines = [
        strategy,
        "",
        "OUTPUT FORMAT:",
        "Respond ONLY with valid JSON. No explanation outside the JSON.",
        "",
        '{',
        '  "reasoning": "Brief explanation of your analysis and decisions",',
        '  "trades": [',
        '    {"side": "BUY"|"SELL", "symbol": "...", "quantity": N}',
        '    or',
        '    {"side": "BUY"|"SELL", "symbol": "...", "amount": N}',
        '  ]',
        '}',
        "",
        "TRADE FORMAT:",
        '- Use "amount" for dollar-amount orders (e.g. {"amount": 500} to invest $500). Best for buys.',
        '- Use "quantity" for share-count orders (e.g. {"quantity": 2.5} for 2.5 shares). Best for sells.',
        "- Provide exactly one of quantity or amount per trade, not both.",
        '- Use an empty array if no trades: {"trades": [], "reasoning": "..."}',
        "",
        "CONSTRAINTS:",
        "- Only trade symbols listed in the market data below.",
        "- Only trade if you have conviction based on the data and your strategy.",
        f"- You may hold at most {max_positions} positions. If you are at or over the limit, you MUST sell before opening any new positions.",
    ]
    return "\n".join(lines)


def build_user_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
    discovery: list[dict] | None = None,
    max_positions: int = 10,
    market_status: str | None = None,
    remaining_opportunities: int | None = None,
) -> str:
    total_value = summary.get("portfolio_value", 0) + summary["balance"]
    position_count = len(holdings)
    if position_count >= max_positions:
        positions_str = f"Positions: {position_count}/{max_positions} ⚠ OVER LIMIT — sell to reduce"
    else:
        positions_str = f"Positions: {position_count}/{max_positions}"
    lines = [
        f"ACCOUNT: {_fmt_currency(summary['balance'])} cash"
        f" | Portfolio value: {_fmt_currency(total_value)}"
        f" | Total P&L: {_fmt_percent(summary['total_pnl_percent'])}"
        f" | {positions_str}",
        "",
    ]

    # Market context
    if market_status is not None:
        if market_status == "OPEN" and remaining_opportunities is not None:
            if remaining_opportunities == 0:
                market_line = "MARKET: OPEN | No more trading opportunities today"
            elif remaining_opportunities == 1:
                market_line = "MARKET: OPEN | Last trading opportunity today"
            else:
                market_line = f"MARKET: OPEN | ~{remaining_opportunities} trading opportunities remaining today"
        else:
            market_line = f"MARKET: {market_status}"
        lines.append(market_line)
        lines.append("")

    # Holdings
    lines.append("HOLDINGS:")
    if holdings:
        for h in holdings:
            lines.append(
                f"  {h['symbol']}: {h['quantity']} shares @ avg {_fmt_currency(h['avg_cost_basis'])}"
                f" | now {_fmt_currency(h['current_price'])}"
                f" | P&L: {_fmt_currency(h['unrealized_pnl'])} ({_fmt_percent(h['unrealized_pnl_percent'])})"
            )
    else:
        lines.append("  No current holdings.")
    lines.append("")

    # Watchlist quotes
    if watchlist_quotes:
        lines.append("WATCHLIST:")
        for symbol, q in watchlist_quotes.items():
            lines.append(f"  {symbol}: {_fmt_currency(q['price'])} ({_fmt_percent(q['percent_change'])})")
        lines.append("")

    # Discovery candidates
    if discovery:
        lines.append("DISCOVERY CANDIDATES (new opportunities found by market scan):")
        for c in discovery:
            label = c["symbol"]
            if c.get("name"):
                label += f" ({c['name']})"
            if c.get("sector"):
                label += f" [{c['sector']}]"
            lines.append(
                f"  {label}: {_fmt_currency(c['price'])} ({_fmt_percent(c['percent_change'])})"
            )
        lines.append("")

    # Recent trades
    lines.append("RECENT TRADES:")
    if recent_trades:
        for t in recent_trades:
            date = t["created_at"][:10] if isinstance(t["created_at"], str) else str(t["created_at"])[:10]
            lines.append(
                f"  {date} {t['side']} {t['symbol']} x{t['quantity']} @ {_fmt_currency(t['price_per_share'])}"
            )
    else:
        lines.append("  No recent trades.")

    prompt = "\n".join(lines)
    logger.debug("[prompt] User prompt:\n%s", prompt)
    return prompt
