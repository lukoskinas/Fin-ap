import logging

logger = logging.getLogger(__name__)


def _format_currency(value: float) -> str:
    return f"${value:,.2f}"


def _format_percent(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_trading_prompt(
    summary: dict,
    holdings: list[dict],
    watchlist_quotes: dict[str, dict],
    recent_trades: list[dict],
) -> str:
    lines = [
        "You are a stock trading agent. Analyze the market data and decide trades.",
        "",
        f"ACCOUNT: {_format_currency(summary['balance'])} cash | Total P&L: {_format_percent(summary['total_pnl_percent'])}",
        "",
    ]

    # Holdings
    lines.append("HOLDINGS:")
    if holdings:
        for h in holdings:
            lines.append(
                f"  {h['symbol']}: {h['quantity']} shares @ avg {_format_currency(h['avg_cost_basis'])} "
                f"| now {_format_currency(h['current_price'])} "
                f"| P&L: {_format_currency(h['unrealized_pnl'])} ({_format_percent(h['unrealized_pnl_percent'])})"
            )
    else:
        lines.append("  No current holdings.")
    lines.append("")

    # Watchlist quotes
    if watchlist_quotes:
        lines.append("WATCHLIST QUOTES:")
        for symbol, q in watchlist_quotes.items():
            lines.append(f"  {symbol}: {_format_currency(q['price'])} ({_format_percent(q['percent_change'])})")
        lines.append("")

    # Recent trades
    lines.append("RECENT TRADES:")
    if recent_trades:
        for t in recent_trades:
            date = t["created_at"][:10] if isinstance(t["created_at"], str) else str(t["created_at"])[:10]
            lines.append(
                f"  {date} {t['side']} {t['symbol']} x{t['quantity']} @ {_format_currency(t['price_per_share'])}"
            )
    else:
        lines.append("  No recent trades.")
    lines.append("")

    # Rules
    lines.extend([
        "RULES:",
        '- Respond ONLY with valid JSON',
        '- Format: {"trades": [{"side": "BUY"|"SELL", "symbol": "...", "quantity": N}, ...]}',
        '- Use an empty array if no trades: {"trades": []}',
        '- Only trade symbols listed above. Only trade if you have conviction.',
        '',
        'Respond with JSON only, no explanation.',
    ])

    prompt = "\n".join(lines)
    estimated_tokens = len(prompt) // 4  # rough estimate
    logger.info("[prompt] Prompt built: ~%d tokens (estimated)", estimated_tokens)
    logger.debug("[prompt] Full prompt:\n%s", prompt)
    return prompt
