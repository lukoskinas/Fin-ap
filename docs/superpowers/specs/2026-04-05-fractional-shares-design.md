# Fractional Shares Support

**Date:** 2026-04-05
**Status:** Approved

## Overview

Enable purchasing and selling of fractional shares (to 2 decimal places), similar to Robinhood. Users can place orders by share quantity (e.g., 0.50 shares) or by dollar amount (e.g., $100 of AAPL). Dollar-amount orders calculate the resulting fractional quantity by truncating to 2 decimal places, ensuring the user never spends more than the stated amount.

## Design Decisions

- **Precision**: 2 decimal places (0.01 minimum increment)
- **Rounding**: Truncate (round down) everywhere — dollar-to-shares conversion, sell percentage buttons
- **Order modes**: Quantity-based or dollar-amount-based (exactly one per order)
- **Minimum order**: 0.01 shares after any conversion

## Section 1: Database & Model Changes

No Alembic in this project — tables are created via `Base.metadata.create_all()`. A SQL migration script handles existing data.

### Column type changes

| Table      | Column     | Current   | New              |
|------------|------------|-----------|------------------|
| `trades`   | `quantity` | `Integer` | `Numeric(18, 2)` |
| `holdings` | `quantity` | `Integer` | `Numeric(18, 2)` |

### New column

| Table    | Column   | Type              | Nullable | Purpose                                |
|----------|----------|-------------------|----------|----------------------------------------|
| `trades` | `amount` | `Numeric(18, 2)`  | Yes      | Requested dollar amount (if applicable) |

### Python model changes

- `Trade.quantity`: `Mapped[int]` -> `Mapped[Decimal]`
- `Holding.quantity`: `Mapped[int]` -> `Mapped[Decimal]`
- `Trade.amount`: new `Mapped[Decimal | None]` field

### Migration script (`scripts/migrate_fractional.sql`)

```sql
ALTER TABLE trades ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE holdings ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE trades ADD COLUMN amount NUMERIC(18, 2);
```

Existing integer values convert losslessly to `Numeric(18, 2)`.

## Section 2: API Schema Changes

### `TradeCreate`

```python
class TradeCreate(BaseModel):
    account_id: uuid.UUID
    symbol: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: Decimal | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0)
```

- A `model_validator` ensures exactly one of `quantity` or `amount` is provided.
- If `amount` is given, backend calculates `quantity = truncate(amount / price, 2)`.
- Reject if calculated quantity < 0.01.

### `TradeResponse`

- `quantity`: `int` -> `float`
- Add `amount: float | None` — echoes back the requested dollar amount if order was dollar-based.

### `HoldingResponse`

- `quantity`: `int` -> `float`

## Section 3: Trade Execution Logic

Changes to `place_trade()` in `backend/app/routers/trades.py`:

1. **Resolve quantity**: If `amount` is provided, fetch price, then `quantity = truncate(amount / price, 2)`. Validate `quantity >= 0.01`.
2. **Total cost**: `price * quantity` — both `Decimal`, exact arithmetic.
3. **Buy path**: Unchanged logic, now works with `Decimal` quantities. Weighted avg cost basis math is already multiplication/division.
4. **Sell path**: Compare `holding.quantity < quantity` using `Decimal`. Delete holding when `quantity == 0` (exact comparison safe with `Decimal`).
5. **Store amount**: Save `body.amount` on the `Trade` record if provided.

### Truncation helper

```python
from decimal import Decimal, ROUND_DOWN

def truncate_decimal(value: Decimal, places: int = 2) -> Decimal:
    quantize_str = Decimal(10) ** -places
    return value.quantize(quantize_str, rounding=ROUND_DOWN)
```

## Section 4: Frontend Changes

### `api.ts`

- `Trade` interface: `quantity` stays `number` (works for floats), add `amount?: number`.
- `trades.place()`: accept optional `amount` parameter, send either `quantity` or `amount` in the body (not both).

### `TradeForm.tsx`

- Add a **Shares / Dollars** toggle (styled like the BUY/SELL toggle).
- **Shares mode**: `<input type="number" step="0.01" min="0.01">`. Replace `parseInt` with `parseFloat`.
- **Dollars mode**: `<input type="number" step="0.01" min="0.01">`. Display "Est. Shares" as `truncate(amount / price, 2)` alongside "Est. Total".
- Send `quantity` or `amount` to the API depending on active mode.

### `SellDialog.tsx`

- Replace `parseInt` with `parseFloat`.
- Change `min="1"` to `min="0.01"`, add `step="0.01"`.
- Percentage buttons: `truncate(holding.quantity * pct, 2)` instead of `Math.floor`.
- Validation: `qty >= 0.01 && qty <= holding.quantity`.
- Display quantities with 2 decimal places (e.g., "Sell 0.50 Shares").

### `HoldingsTable.tsx`

- Display `quantity` with up to 2 decimal places instead of as an integer.

## Testing

### Backend tests (additions to `test_trades.py`)

- Buy fractional quantity (e.g., 0.50 shares) — verify trade record and holding
- Buy by dollar amount — verify quantity is truncated correctly
- Sell fractional quantity — verify balance and holding update
- Sell percentage buttons logic (truncation, not rounding)
- Reject order with both `quantity` and `amount` (422)
- Reject order with neither `quantity` nor `amount` (422)
- Reject dollar amount too small to buy 0.01 shares (400)
- Existing integer-quantity tests continue to pass (backwards compatibility)

### Frontend

- Manual verification of Shares/Dollars toggle
- Manual verification of fractional display in holdings table and sell dialog

## Files Modified

### Backend
- `backend/app/models.py` — column type changes, new `amount` column
- `backend/app/schemas.py` — schema field type changes, new validator
- `backend/app/routers/trades.py` — quantity resolution, truncation helper
- `backend/app/routers/portfolio.py` — no logic changes needed (already uses multiplication)
- `backend/tests/test_trades.py` — new fractional share tests
- `scripts/migrate_fractional.sql` — new file, migration for existing databases

### Frontend
- `frontend/src/lib/api.ts` — type changes, `place()` signature update
- `frontend/src/components/TradeForm.tsx` — Shares/Dollars toggle, fractional input
- `frontend/src/components/SellDialog.tsx` — fractional sell support
- `frontend/src/components/HoldingsTable.tsx` — fractional display
