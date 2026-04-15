# Fractional Shares Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable purchasing and selling of fractional shares (to 2 decimal places) with support for dollar-amount orders.

**Architecture:** Change `Trade.quantity` and `Holding.quantity` from `Integer` to `Numeric(18, 2)`. Add optional `Trade.amount` column for dollar-based orders. Backend resolves dollar amounts to fractional quantities via truncation. Frontend adds Shares/Dollars toggle to TradeForm and fractional support to SellDialog/HoldingsTable.

**Tech Stack:** Python/FastAPI, SQLAlchemy, Pydantic, PostgreSQL, Next.js/React/TypeScript

---

## File Structure

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `backend/app/models.py` | Change `quantity` columns to `Numeric(18, 2)`, add `amount` column to `Trade` |
| Modify | `backend/app/schemas.py` | Change `TradeCreate` to accept `Decimal` quantity or amount, update response types |
| Modify | `backend/app/routers/trades.py` | Add `truncate_decimal` helper, resolve dollar-amount orders, use Decimal quantities |
| Modify | `backend/app/routers/portfolio.py` | No logic changes needed (already uses Decimal multiplication) |
| Modify | `backend/tests/test_trades.py` | Add fractional share and dollar-amount tests |
| Create | `scripts/migrate_fractional.sql` | SQL migration for existing databases |
| Modify | `frontend/src/lib/api.ts` | Add `amount` to Trade interface and `place()` signature |
| Modify | `frontend/src/components/TradeForm.tsx` | Add Shares/Dollars toggle, fractional input |
| Modify | `frontend/src/components/SellDialog.tsx` | Fractional sell support |
| Modify | `frontend/src/components/HoldingsTable.tsx` | Fractional display |

---

### Task 1: Database & Model Changes

**Files:**
- Modify: `backend/app/models.py:49-61` (Trade model)
- Modify: `backend/app/models.py:64-80` (Holding model)

- [ ] **Step 1: Update Trade model**

In `backend/app/models.py`, change the `Trade` class:

```python
class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    symbol: Mapped[str] = mapped_column(String(20))
    side: Mapped[TradeSide] = mapped_column(Enum(TradeSide))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    price_per_share: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    total_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    account: Mapped["Account"] = relationship(back_populates="trades")
```

Changes from current:
- `quantity`: `Mapped[int]` with `Integer` → `Mapped[Decimal]` with `Numeric(18, 2)`
- Added `amount`: `Mapped[Decimal | None]` with `Numeric(18, 2)`, nullable

- [ ] **Step 2: Update Holding model**

In `backend/app/models.py`, change the `Holding` class `quantity` field:

```python
quantity: Mapped[Decimal] = mapped_column(Numeric(18, 2))
```

Change from current: `Mapped[int]` with `Integer` → `Mapped[Decimal]` with `Numeric(18, 2)`

- [ ] **Step 3: Verify models load without errors**

Run: `cd /home/potato/claude/Fin-ap/backend && python -c "from app.models import Trade, Holding; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add backend/app/models.py
git commit -m "feat: change quantity columns to Numeric(18,2), add trade amount column"
```

---

### Task 2: Schema Changes

**Files:**
- Modify: `backend/app/schemas.py:48-65`

- [ ] **Step 1: Update TradeCreate schema**

In `backend/app/schemas.py`, replace the `TradeCreate` class with:

```python
from pydantic import BaseModel, Field, model_validator

class TradeCreate(BaseModel):
    account_id: uuid.UUID
    symbol: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: Decimal | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def exactly_one_of_quantity_or_amount(self):
        if self.quantity is not None and self.amount is not None:
            raise ValueError("Provide exactly one of quantity or amount, not both")
        if self.quantity is None and self.amount is None:
            raise ValueError("Provide exactly one of quantity or amount")
        return self
```

Changes from current:
- `quantity`: `int = Field(gt=0)` → `Decimal | None = Field(default=None, gt=0)`
- Added `amount`: `Decimal | None = Field(default=None, gt=0)`
- Added `model_validator` import and validator method
- Added `Decimal` to existing imports if not already there (it is already imported)

- [ ] **Step 2: Update TradeResponse schema**

Change the `TradeResponse` class:

```python
class TradeResponse(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    symbol: str
    side: str
    quantity: float
    price_per_share: float
    total_cost: float
    amount: float | None = None
    created_at: datetime

    model_config = {"from_attributes": True, "use_enum_values": True}
```

Changes from current:
- `quantity`: `int` → `float`
- Added `amount: float | None = None`

- [ ] **Step 3: Update HoldingResponse schema**

Change the `HoldingResponse` class `quantity` field:

```python
quantity: float
```

Change from current: `int` → `float`

- [ ] **Step 4: Verify schemas load without errors**

Run: `cd /home/potato/claude/Fin-ap/backend && python -c "from app.schemas import TradeCreate, TradeResponse, HoldingResponse; print('OK')"`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add backend/app/schemas.py
git commit -m "feat: update schemas for fractional shares and dollar-amount orders"
```

---

### Task 3: Trade Execution Logic

**Files:**
- Modify: `backend/app/routers/trades.py`

- [ ] **Step 1: Add truncation helper**

At the top of `backend/app/routers/trades.py`, after the existing imports, add:

```python
from decimal import ROUND_DOWN


def truncate_decimal(value: Decimal, places: int = 2) -> Decimal:
    quantize_str = Decimal(10) ** -places
    return value.quantize(quantize_str, rounding=ROUND_DOWN)
```

- [ ] **Step 2: Update place_trade to resolve dollar-amount orders**

Replace the `place_trade` function body. The full updated function:

```python
@router.post("", response_model=TradeResponse, status_code=201)
def place_trade(
    body: TradeCreate,
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    account = db.query(Account).filter(Account.id == body.account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    symbol = body.symbol.upper()
    price = finnhub.get_price(symbol, db)
    if price is None:
        raise HTTPException(status_code=404, detail="Symbol not found")

    # Resolve quantity from dollar amount if needed
    if body.amount is not None:
        quantity = truncate_decimal(body.amount / price)
        if quantity < Decimal("0.01"):
            raise HTTPException(
                status_code=400,
                detail="Amount too small to buy minimum 0.01 shares",
            )
    else:
        quantity = body.quantity

    total_cost = price * quantity
    side = TradeSide(body.side)

    if side == TradeSide.BUY:
        if account.balance < total_cost:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient balance. Current balance: {account.balance}",
            )
        account.balance -= total_cost

        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if holding:
            total_shares = holding.quantity + quantity
            holding.avg_cost_basis = (
                (holding.avg_cost_basis * holding.quantity) + (price * quantity)
            ) / total_shares
            holding.quantity = total_shares
        else:
            holding = Holding(
                account_id=account.id,
                symbol=symbol,
                quantity=quantity,
                avg_cost_basis=price,
            )
            db.add(holding)

    elif side == TradeSide.SELL:
        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if not holding or holding.quantity < quantity:
            current = holding.quantity if holding else 0
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient shares. Currently holding {current} shares of {symbol}",
            )
        account.balance += total_cost
        holding.quantity -= quantity
        if holding.quantity == 0:
            db.delete(holding)

    trade = Trade(
        account_id=account.id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price_per_share=price,
        total_cost=total_cost,
        amount=body.amount,
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade
```

Key changes from current:
- Added quantity resolution from `body.amount` with truncation and minimum check
- Changed all `body.quantity` references to resolved `quantity` local variable
- Added `amount=body.amount` to the `Trade` constructor

- [ ] **Step 3: Verify the router loads without errors**

Run: `cd /home/potato/claude/Fin-ap/backend && python -c "from app.routers.trades import router; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add backend/app/routers/trades.py
git commit -m "feat: support fractional quantities and dollar-amount orders in trade execution"
```

---

### Task 4: Backend Tests — Existing Tests Pass

**Files:**
- Test: `backend/tests/test_trades.py`

- [ ] **Step 1: Run existing tests to verify backwards compatibility**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest tests/test_trades.py -v`
Expected: All 13 existing tests PASS. Integer quantities should work exactly as before since `int` values convert cleanly to `Numeric(18, 2)`.

If any tests fail due to type changes (e.g., `quantity` now returns `10.0` instead of `10` in responses), update assertions accordingly — the `TradeResponse.quantity` is now `float`, so `10` becomes `10.0`.

- [ ] **Step 2: Fix any failing assertion types**

If `test_buy_stock` fails because `data["quantity"]` is `10.0` not `10`, update the assertion:

```python
assert data["quantity"] == 10  # float 10.0 == int 10 in Python, so this should still pass
```

This should not require changes — Python's `==` treats `10 == 10.0` as `True`. But verify.

- [ ] **Step 3: Commit if any fixes were needed**

```bash
git add backend/tests/test_trades.py
git commit -m "test: fix existing test assertions for Decimal quantity type"
```

---

### Task 5: Backend Tests — Fractional Share Tests

**Files:**
- Modify: `backend/tests/test_trades.py`

- [ ] **Step 1: Write test for buying fractional shares**

Add to `backend/tests/test_trades.py`:

```python
def test_buy_fractional_shares(client):
    """Buy 0.50 shares and verify trade record and holding."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 0.50,
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["quantity"] == 0.50
    assert float(data["price_per_share"]) == 182.50
    assert float(data["total_cost"]) == 91.25  # 182.50 * 0.50

    # Verify holding
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = resp.json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["quantity"] == 0.50
```

- [ ] **Step 2: Run the test to verify it passes**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest tests/test_trades.py::test_buy_fractional_shares -v`
Expected: PASS

- [ ] **Step 3: Write test for buying by dollar amount**

Add to `backend/tests/test_trades.py`:

```python
def test_buy_by_dollar_amount(client):
    """Buy $100 of AAPL at $182.50 -> truncate(100/182.50, 2) = 0.54 shares."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "amount": 100,
    })
    assert resp.status_code == 201
    data = resp.json()
    # 100 / 182.50 = 0.5479... truncated to 0.54
    assert data["quantity"] == 0.54
    assert float(data["amount"]) == 100.0
    # total_cost = 182.50 * 0.54 = 98.55
    assert float(data["total_cost"]) == 98.55
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest tests/test_trades.py::test_buy_by_dollar_amount -v`
Expected: PASS

- [ ] **Step 5: Write test for selling fractional shares**

Add to `backend/tests/test_trades.py`:

```python
def test_sell_fractional_shares(client):
    """Sell 0.25 shares from a fractional holding."""
    account_id = _create_account(client, balance=10000)
    # Buy 0.50 shares
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 0.50,
    })
    # Sell 0.25 shares
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 0.25,
    })
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 0.25

    # Verify holding updated
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = resp.json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["quantity"] == 0.25

    # Verify balance: started 10000, bought 0.50*182.50=91.25, sold 0.25*182.50=45.625 -> 45.62 (Numeric truncation)
    account = client.get(f"/api/accounts/{account_id}").json()
    expected_balance = 10000 - 91.25 + 45.625
    assert abs(float(account["balance"]) - expected_balance) < 0.01
```

- [ ] **Step 6: Run the test to verify it passes**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest tests/test_trades.py::test_sell_fractional_shares -v`
Expected: PASS

- [ ] **Step 7: Write validation tests**

Add to `backend/tests/test_trades.py`:

```python
def test_reject_both_quantity_and_amount(client):
    """Providing both quantity and amount should return 422."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 1,
        "amount": 100,
    })
    assert resp.status_code == 422


def test_reject_neither_quantity_nor_amount(client):
    """Providing neither quantity nor amount should return 422."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
    })
    assert resp.status_code == 422


def test_reject_amount_too_small(client):
    """Dollar amount too small to buy 0.01 shares should return 400."""
    account_id = _create_account(client)
    # AAPL is $182.50, so 0.01 shares = $1.825. $1 would give 0.005 -> truncated to 0.00
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "amount": 1,
    })
    assert resp.status_code == 400
    assert "too small" in resp.json()["detail"].lower()
```

- [ ] **Step 8: Run all new tests**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest tests/test_trades.py -v`
Expected: All tests PASS (existing + new)

- [ ] **Step 9: Commit**

```bash
git add backend/tests/test_trades.py
git commit -m "test: add fractional shares and dollar-amount order tests"
```

---

### Task 6: SQL Migration Script

**Files:**
- Create: `scripts/migrate_fractional.sql`

- [ ] **Step 1: Create the migration script**

Create `scripts/migrate_fractional.sql`:

```sql
-- Fractional Shares Migration
-- Run against existing databases to update column types.
-- Existing integer values convert losslessly to NUMERIC(18, 2).

ALTER TABLE trades ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE holdings ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE trades ADD COLUMN IF NOT EXISTS amount NUMERIC(18, 2);
```

- [ ] **Step 2: Commit**

```bash
git add scripts/migrate_fractional.sql
git commit -m "feat: add SQL migration script for fractional shares"
```

---

### Task 7: Frontend — API Client Changes

**Files:**
- Modify: `frontend/src/lib/api.ts:91-115`

- [ ] **Step 1: Update Trade interface**

In `frontend/src/lib/api.ts`, update the `Trade` interface:

```typescript
export interface Trade {
  id: string;
  account_id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price_per_share: number;
  total_cost: number;
  amount?: number;
  created_at: string;
}
```

Change from current: Added `amount?: number`

- [ ] **Step 2: Update trades.place() signature**

Update the `trades` object's `place` method:

```typescript
export const trades = {
  place: (
    account_id: string,
    symbol: string,
    side: "BUY" | "SELL",
    opts: { quantity: number } | { amount: number },
  ) =>
    request<Trade>("/api/trades", {
      method: "POST",
      body: JSON.stringify({ account_id, symbol, side, ...opts }),
    }),
  list: (account_id: string, limit = 50, offset = 0) =>
    request<TradeList>(`/api/trades?account_id=${account_id}&limit=${limit}&offset=${offset}`),
};
```

Change from current: `quantity: number` parameter → `opts: { quantity: number } | { amount: number }` to enforce exactly one.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/lib/api.ts
git commit -m "feat: update API client for fractional shares and dollar-amount orders"
```

---

### Task 8: Frontend — TradeForm with Shares/Dollars Toggle

**Files:**
- Modify: `frontend/src/components/TradeForm.tsx`

- [ ] **Step 1: Add order mode state and update input handling**

In `TradeForm.tsx`, add a new state variable after the existing state declarations (line 18):

```typescript
const [orderMode, setOrderMode] = useState<"shares" | "dollars">("shares");
const [inputValue, setInputValue] = useState("1");
```

Remove the existing `quantity` state variable (`const [quantity, setQuantity] = useState("1");`).

- [ ] **Step 2: Add truncation helper**

Add this helper function inside the component, before `handleSubmit`:

```typescript
function truncateToTwo(n: number): number {
  return Math.trunc(n * 100) / 100;
}
```

- [ ] **Step 3: Update handleSubmit**

Replace the `handleSubmit` function:

```typescript
async function handleSubmit(e: React.FormEvent) {
  e.preventDefault();
  if (!selectedSymbol || !quote) return;
  setError("");
  setLoading(true);
  try {
    const parsed = parseFloat(inputValue);
    if (isNaN(parsed) || parsed <= 0) return;
    const opts =
      orderMode === "shares"
        ? { quantity: parsed }
        : { amount: parsed };
    await trades.place(accountId, selectedSymbol, side, opts);
    onTradeComplete();
    setSelectedSymbol("");
    setQuery("");
    setQuote(null);
    setInputValue("1");
  } catch (err) {
    setError(err instanceof Error ? err.message : "Trade failed");
  } finally {
    setLoading(false);
  }
}
```

- [ ] **Step 4: Update estimated total calculation**

Replace the `estimatedTotal` line:

```typescript
const parsedInput = parseFloat(inputValue || "0");
const estimatedShares =
  orderMode === "dollars" && quote && quote.price > 0
    ? truncateToTwo(parsedInput / quote.price)
    : null;
const estimatedTotal =
  quote
    ? orderMode === "shares"
      ? quote.price * parsedInput
      : quote.price * (estimatedShares ?? 0)
    : 0;
```

- [ ] **Step 5: Add Shares/Dollars toggle to the JSX**

After the Side toggle `<div className="mb-3">` block (after line 119 in current file), add the order mode toggle:

```tsx
<div className="mb-3">
  <label className="block text-xs text-gray-500 uppercase mb-1">Order Type</label>
  <div className="flex gap-2">
    <button
      type="button"
      onClick={() => { setOrderMode("shares"); setInputValue("1"); }}
      className={`flex-1 py-2 rounded text-sm font-bold ${
        orderMode === "shares"
          ? "bg-blue-900 border border-blue-500 text-blue-400"
          : "bg-gray-800 border border-gray-600 text-gray-400"
      }`}
    >
      Shares
    </button>
    <button
      type="button"
      onClick={() => { setOrderMode("dollars"); setInputValue("100"); }}
      className={`flex-1 py-2 rounded text-sm font-bold ${
        orderMode === "dollars"
          ? "bg-blue-900 border border-blue-500 text-blue-400"
          : "bg-gray-800 border border-gray-600 text-gray-400"
      }`}
    >
      Dollars
    </button>
  </div>
</div>
```

- [ ] **Step 6: Update the quantity input**

Replace the Quantity input `<div className="mb-3">` block:

```tsx
<div className="mb-3">
  <label className="block text-xs text-gray-500 uppercase mb-1">
    {orderMode === "shares" ? "Quantity" : "Amount ($)"}
  </label>
  <input
    type="number"
    value={inputValue}
    onChange={(e) => setInputValue(e.target.value)}
    min="0.01"
    step="0.01"
    className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm text-white"
  />
</div>
```

- [ ] **Step 7: Update the estimate display**

Replace the `{quote && (` block:

```tsx
{quote && (
  <div className="mb-4 bg-gray-800 rounded p-3 text-sm">
    <div className="flex justify-between text-gray-400">
      <span>Price</span>
      <span className="text-white">${quote.price.toFixed(2)}</span>
    </div>
    {estimatedShares !== null && (
      <div className="flex justify-between text-gray-400 mt-1">
        <span>Est. Shares</span>
        <span className="text-white">{estimatedShares.toFixed(2)}</span>
      </div>
    )}
    <div className="flex justify-between font-bold mt-1">
      <span>Est. Total</span>
      <span className="text-white">${estimatedTotal.toFixed(2)}</span>
    </div>
  </div>
)}
```

- [ ] **Step 8: Verify frontend compiles**

Run: `cd /home/potato/claude/Fin-ap/frontend && npx next build 2>&1 | tail -5`
Expected: Build succeeds (or at least TradeForm.tsx has no compile errors)

- [ ] **Step 9: Commit**

```bash
git add frontend/src/components/TradeForm.tsx
git commit -m "feat: add Shares/Dollars toggle to TradeForm for fractional orders"
```

---

### Task 9: Frontend — SellDialog Fractional Support

**Files:**
- Modify: `frontend/src/components/SellDialog.tsx`

- [ ] **Step 1: Add truncation helper and update parsing**

In `SellDialog.tsx`, add the helper inside the component (after the state declarations):

```typescript
function truncateToTwo(n: number): number {
  return Math.trunc(n * 100) / 100;
}
```

- [ ] **Step 2: Update qty calculation and validation**

Replace the current `qty` and `isValid` lines:

```typescript
const qty = parseFloat(quantity) || 0;
const isValid = qty >= 0.01 && qty <= holding.quantity;
```

Changes from current:
- `parseInt` → `parseFloat`
- `qty >= 1` → `qty >= 0.01`

- [ ] **Step 3: Update setPercent function**

Replace the `setPercent` function:

```typescript
function setPercent(pct: number) {
  setQuantity(truncateToTwo(holding.quantity * pct).toString());
}
```

Change from current: `Math.floor` → `truncateToTwo`

- [ ] **Step 4: Update trades.place call**

Replace the `trades.place` call in `handleSubmit`:

```typescript
await trades.place(accountId, holding.symbol, "SELL", { quantity: qty });
```

Change from current: `qty` → `{ quantity: qty }` to match new API signature.

- [ ] **Step 5: Update input attributes**

Change the `<input type="number">`:

```tsx
<input
  type="number"
  value={quantity}
  onChange={(e) => setQuantity(e.target.value)}
  min="0.01"
  step="0.01"
  max={holding.quantity}
  className="flex-1 bg-gray-800 border border-gray-600 rounded px-3 py-2 text-white"
/>
```

Changes from current: `min="1"` → `min="0.01"`, added `step="0.01"`

- [ ] **Step 6: Update shares display to show decimal places**

In the "Shares owned" display section, change:

```tsx
<div className="text-white font-bold">{holding.quantity.toFixed(2)}</div>
```

Change from current: `{holding.quantity}` → `{holding.quantity.toFixed(2)}`

Update the submit button text:

```tsx
{loading ? "Selling..." : `Sell ${qty.toFixed(2)} Share${qty !== 1 ? "s" : ""}`}
```

Change from current: `${qty}` → `${qty.toFixed(2)}`

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/SellDialog.tsx
git commit -m "feat: add fractional share support to SellDialog"
```

---

### Task 10: Frontend — HoldingsTable Fractional Display

**Files:**
- Modify: `frontend/src/components/HoldingsTable.tsx:53`

- [ ] **Step 1: Update quantity display**

In `HoldingsTable.tsx`, change the quantity cell:

```tsx
<td className="px-4 py-2">{h.quantity.toFixed(2)}</td>
```

Change from current: `{h.quantity}` → `{h.quantity.toFixed(2)}`

- [ ] **Step 2: Verify frontend compiles**

Run: `cd /home/potato/claude/Fin-ap/frontend && npx next build 2>&1 | tail -5`
Expected: Build succeeds

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/HoldingsTable.tsx
git commit -m "feat: display fractional quantities in holdings table"
```

---

### Task 11: Full Backend Test Suite

**Files:**
- Test: `backend/tests/test_trades.py`

- [ ] **Step 1: Run the full test suite**

Run: `cd /home/potato/claude/Fin-ap/backend && pytest -v`
Expected: All tests pass — existing integer tests + new fractional tests

- [ ] **Step 2: Fix any issues and re-run**

If any tests fail, diagnose and fix. Common issues:
- Type comparison failures (`int` vs `float` in assertions)
- Decimal precision mismatches

- [ ] **Step 3: Commit any fixes**

```bash
git add -A
git commit -m "fix: resolve any remaining test issues from fractional shares migration"
```
