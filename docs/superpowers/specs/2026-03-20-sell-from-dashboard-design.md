# Sell from Dashboard — Design Spec

## Overview

Add the ability to sell stock holdings directly from the dashboard by clicking a holding row in the holdings table. Clicking opens a sell modal pre-filled with that stock's position data.

## Decisions Made

- **Trigger:** Clickable holding rows (not buttons or context menus)
- **Modal style:** Detailed — shows full position info, quick-select quantity buttons, realized P/L preview
- **Post-sell:** Modal closes immediately, dashboard refreshes (confirmation screen deferred to future work)
- **Scope:** Dashboard only (Portfolio page unchanged, but designed for easy opt-in later)

## Changes

### 1. HoldingsTable — optional click handler

**File:** `frontend/src/components/HoldingsTable.tsx`

Add an optional `onHoldingClick` prop:

```typescript
interface Props {
  accountId: string;
  onHoldingClick?: (holding: Holding) => void;
}
```

When `onHoldingClick` is provided:
- Table rows get `cursor-pointer` and `hover:bg-gray-800` styling
- Clicking a row calls `onHoldingClick(holding)`

When not provided: rows remain static (current behavior). This keeps the Portfolio page unchanged while allowing it to opt in later.

### 2. SellDialog component

**New file:** `frontend/src/components/SellDialog.tsx`

Props:
```typescript
interface Props {
  holding: Holding;
  accountId: string;
  onComplete: () => void;
  onClose: () => void;
}
```

**Layout:**
- Header: "Sell {SYMBOL}" (red text) + close (×) button
- 2×2 info grid:
  - Shares owned | Avg cost basis
  - Current price | Unrealized P/L (green/red)
- Quantity input: number field, min 1, max = holding.quantity
- Quick-select buttons: 25%, 50%, All (25%/50% round down)
- Summary section:
  - Estimated proceeds: quantity × current_price
  - Realized P/L estimate: (current_price − avg_cost_basis) × quantity
- Submit button: "Sell {N} Shares" — red background, disabled while loading or quantity is invalid
- Error message area below button

**Behavior:**
- On submit: calls `trades.place(accountId, symbol, "SELL", quantity)`
- On success: calls `onComplete()` — no confirmation screen
- Modal overlay: `fixed inset-0 bg-black/50 z-50` (matches existing `CreateAccountDialog` pattern)

**Future extensibility:** Internal `step` state (`"form" | "confirmation"`) starts at `"form"` and proceeds directly to `onComplete()`. A confirmation step can be inserted later without changing the component's external API.

### 3. Dashboard wiring

**File:** `frontend/src/app/page.tsx`

- Add `selectedHolding` state (`Holding | null`, initially `null`)
- Pass `onHoldingClick={setSelectedHolding}` to `HoldingsTable`
- Render `SellDialog` when `selectedHolding !== null`:
  - `onComplete`: bumps `refreshKey` (existing pattern) + clears `selectedHolding`
  - `onClose`: clears `selectedHolding`

### What doesn't change

- Portfolio page (`/portfolio`)
- TradeForm sidebar component
- API client (`api.ts`) — `trades.place()` already supports `"SELL"`
- Backend — sell logic already exists
- AccountSummary, Nav, Trade History

## Styling

All new UI follows existing patterns:
- Dark theme: `bg-gray-900`, `border-gray-800`, `text-gray-400` for labels
- Modal: matches `CreateAccountDialog` overlay + card pattern
- Colors: red (`text-red-400`, `bg-red-600`) for sell actions, green/red for P/L
- Tailwind CSS utility classes only
