# Sell from Dashboard — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users sell stock by clicking a holding row on the dashboard, opening a pre-filled sell modal.

**Architecture:** Add an optional `onHoldingClick` callback to `HoldingsTable`, create a new `SellDialog` modal component, and wire them together in the dashboard page. No backend or API changes needed.

**Tech Stack:** React 19, TypeScript, Next.js, Tailwind CSS v4

**Spec:** `docs/superpowers/specs/2026-03-20-sell-from-dashboard-design.md`

---

## File Structure

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `frontend/src/components/HoldingsTable.tsx` | Add optional `onHoldingClick` prop, clickable row styling |
| Create | `frontend/src/components/SellDialog.tsx` | Sell modal with position info, quantity input, quick-select, P/L preview |
| Modify | `frontend/src/app/page.tsx` | Wire `selectedHolding` state, connect HoldingsTable → SellDialog → refresh |

---

### Task 1: Add `onHoldingClick` prop to HoldingsTable

**Files:**
- Modify: `frontend/src/components/HoldingsTable.tsx:6-8` (Props interface)
- Modify: `frontend/src/components/HoldingsTable.tsx:10` (destructure new prop)
- Modify: `frontend/src/components/HoldingsTable.tsx:46` (row className + onClick)

- [ ] **Step 1: Update Props interface**

In `frontend/src/components/HoldingsTable.tsx`, change the Props interface (lines 6-8):

```typescript
interface Props {
  accountId: string;
  onHoldingClick?: (holding: Holding) => void;
}
```

- [ ] **Step 2: Destructure the new prop**

Update the component signature (line 10):

```typescript
export default function HoldingsTable({ accountId, onHoldingClick }: Props) {
```

- [ ] **Step 3: Make rows clickable when handler is provided**

Update the `<tr>` in the map (line 46). Add conditional `cursor-pointer` + `hover:bg-gray-800` classes and an `onClick` handler:

```typescript
<tr
  key={h.symbol}
  className={`border-t border-gray-800${onHoldingClick ? " cursor-pointer hover:bg-gray-800" : ""}`}
  onClick={onHoldingClick ? () => onHoldingClick(h) : undefined}
>
```

- [ ] **Step 4: Verify the build compiles**

Run: `cd frontend && npm run build`

Expected: Build succeeds. No type errors. Portfolio page (`frontend/src/app/portfolio/page.tsx`) continues to work without passing the new prop (it's optional).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/HoldingsTable.tsx
git commit -m "feat: add optional onHoldingClick prop to HoldingsTable"
```

---

### Task 2: Create SellDialog component

**Files:**
- Create: `frontend/src/components/SellDialog.tsx`

**Reference files:**
- `frontend/src/components/CreateAccountDialog.tsx` — modal overlay pattern to follow
- `frontend/src/lib/api.ts:107-115` — `trades.place()` API call
- `frontend/src/lib/api.ts:119-127` — `Holding` interface fields

- [ ] **Step 1: Create the SellDialog component**

Create `frontend/src/components/SellDialog.tsx`:

```typescript
"use client";

import { useState } from "react";
import { trades, Holding } from "@/lib/api";

interface Props {
  holding: Holding;
  accountId: string;
  onComplete: () => void;
  onClose: () => void;
}

export default function SellDialog({ holding, accountId, onComplete, onClose }: Props) {
  const [quantity, setQuantity] = useState(holding.quantity.toString());
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const qty = parseInt(quantity) || 0;
  const isValid = qty >= 1 && qty <= holding.quantity;
  const estimatedProceeds = qty * holding.current_price;
  const realizedPnl = (holding.current_price - holding.avg_cost_basis) * qty;

  function setPercent(pct: number) {
    setQuantity(Math.floor(holding.quantity * pct).toString());
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!isValid) return;
    setError("");
    setLoading(true);
    try {
      await trades.place(accountId, holding.symbol, "SELL", qty);
      onComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sell failed");
    } finally {
      setLoading(false);
    }
  }

  const pnlColor = holding.unrealized_pnl >= 0 ? "text-green-400" : "text-red-400";
  const realizedPnlColor = realizedPnl >= 0 ? "text-green-400" : "text-red-400";

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <form
        onSubmit={handleSubmit}
        className="bg-gray-900 border border-gray-700 rounded-lg p-6 w-full max-w-md"
      >
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-xl font-bold text-red-400">Sell {holding.symbol}</h2>
          <button
            type="button"
            onClick={onClose}
            className="text-gray-500 hover:text-white text-2xl leading-none"
          >
            &times;
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3 bg-gray-800 rounded-lg p-3 mb-4 text-sm">
          <div>
            <span className="text-gray-400 text-xs">Shares owned</span>
            <div className="text-white font-bold">{holding.quantity}</div>
          </div>
          <div className="text-right">
            <span className="text-gray-400 text-xs">Avg cost basis</span>
            <div className="text-white font-bold">${holding.avg_cost_basis.toFixed(2)}</div>
          </div>
          <div>
            <span className="text-gray-400 text-xs">Current price</span>
            <div className="text-white font-bold">${holding.current_price.toFixed(2)}</div>
          </div>
          <div className="text-right">
            <span className="text-gray-400 text-xs">Unrealized P/L</span>
            <div className={`font-bold ${pnlColor}`}>
              {holding.unrealized_pnl >= 0 ? "+" : ""}${holding.unrealized_pnl.toFixed(2)}
            </div>
          </div>
        </div>

        <div className="mb-4">
          <label className="block text-sm text-gray-400 mb-1">Quantity</label>
          <div className="flex gap-2 items-center">
            <input
              type="number"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              min="1"
              max={holding.quantity}
              className="flex-1 bg-gray-800 border border-gray-600 rounded px-3 py-2 text-white"
            />
            <button
              type="button"
              onClick={() => setPercent(0.25)}
              className="bg-gray-800 border border-gray-600 text-gray-400 hover:text-white px-2 py-2 rounded text-xs"
            >
              25%
            </button>
            <button
              type="button"
              onClick={() => setPercent(0.5)}
              className="bg-gray-800 border border-gray-600 text-gray-400 hover:text-white px-2 py-2 rounded text-xs"
            >
              50%
            </button>
            <button
              type="button"
              onClick={() => setQuantity(holding.quantity.toString())}
              className="bg-gray-800 border border-gray-600 text-gray-400 hover:text-white px-2 py-2 rounded text-xs"
            >
              All
            </button>
          </div>
        </div>

        <div className="bg-gray-800 rounded-lg p-3 mb-4 text-sm">
          <div className="flex justify-between mb-1">
            <span className="text-gray-400">Estimated proceeds</span>
            <span className="text-white font-bold">${estimatedProceeds.toFixed(2)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-400">Realized P/L</span>
            <span className={`font-bold ${realizedPnlColor}`}>
              {realizedPnl >= 0 ? "+" : ""}${realizedPnl.toFixed(2)}
            </span>
          </div>
        </div>

        {error && <p className="text-red-400 text-sm mb-4">{error}</p>}

        <button
          type="submit"
          disabled={!isValid || loading}
          className="w-full bg-red-600 hover:bg-red-700 text-white font-bold py-2 px-4 rounded disabled:opacity-50"
        >
          {loading ? "Selling..." : `Sell ${qty} Share${qty !== 1 ? "s" : ""}`}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Verify the build compiles**

Run: `cd frontend && npm run build`

Expected: Build succeeds. `SellDialog` is not rendered anywhere yet but should have no type errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/SellDialog.tsx
git commit -m "feat: add SellDialog component for selling holdings"
```

---

### Task 3: Wire SellDialog into Dashboard

**Files:**
- Modify: `frontend/src/app/page.tsx:1-29`

**Reference files:**
- `frontend/src/components/SellDialog.tsx` — the component we just created
- `frontend/src/components/HoldingsTable.tsx` — now accepts `onHoldingClick`
- `frontend/src/lib/api.ts:119-127` — `Holding` type for import

- [ ] **Step 1: Update the Dashboard component**

Replace the full contents of `frontend/src/app/page.tsx`:

```typescript
"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";
import SellDialog from "@/components/SellDialog";
import { useAccount } from "@/lib/AccountContext";
import { Holding } from "@/lib/api";

export default function Dashboard() {
  const { accountId } = useAccount();
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedHolding, setSelectedHolding] = useState<Holding | null>(null);

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  function handleSellComplete() {
    setSelectedHolding(null);
    setRefreshKey((k) => k + 1);
  }

  return (
    <div className="flex gap-6">
      <div className="flex-1">
        <AccountSummary key={`summary-${refreshKey}`} accountId={accountId} />
        <HoldingsTable
          key={`holdings-${refreshKey}`}
          accountId={accountId}
          onHoldingClick={setSelectedHolding}
        />
      </div>
      <TradeForm
        accountId={accountId}
        onTradeComplete={() => setRefreshKey((k) => k + 1)}
      />
      {selectedHolding && (
        <SellDialog
          holding={selectedHolding}
          accountId={accountId}
          onComplete={handleSellComplete}
          onClose={() => setSelectedHolding(null)}
        />
      )}
    </div>
  );
}
```

- [ ] **Step 2: Verify the build compiles**

Run: `cd frontend && npm run build`

Expected: Build succeeds with no errors.

- [ ] **Step 3: Manual smoke test**

Start the dev servers:
```bash
cd backend && uvicorn app.main:app --reload --port 8000 &
cd frontend && npm run dev &
```

Test these scenarios:
1. Dashboard loads — holdings table rows show hover highlight (cursor pointer, gray background on hover)
2. Click a holding row — sell modal opens with correct symbol, shares, cost basis, current price, P/L
3. Quick-select buttons (25%, 50%, All) correctly set the quantity field (25%/50% round down)
4. Estimated proceeds and realized P/L update as quantity changes
5. Submit a sell — modal closes, dashboard refreshes (account summary and holdings update)
6. Try selling more shares than owned — submit button disabled
7. Try selling with quantity 0 or empty — submit button disabled
8. Portfolio page (`/portfolio`) — rows are NOT clickable (no hover, no cursor change)
9. Close modal via × button — modal dismisses, no side effects

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/page.tsx
git commit -m "feat: wire sell dialog into dashboard for click-to-sell holdings"
```
