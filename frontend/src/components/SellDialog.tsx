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

  function truncateToTwo(n: number): number {
    return Math.trunc(n * 100) / 100;
  }

  const qty = parseFloat(quantity) || 0;
  const isValid = qty >= 0.01 && qty <= holding.quantity;
  const estimatedProceeds = qty * holding.current_price;
  const realizedPnl = (holding.current_price - holding.avg_cost_basis) * qty;

  function setPercent(pct: number) {
    setQuantity(truncateToTwo(holding.quantity * pct).toString());
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!isValid) return;
    setError("");
    setLoading(true);
    try {
      await trades.place(accountId, holding.symbol, "SELL", { quantity: qty });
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
            <div className="text-white font-bold">{holding.quantity.toFixed(2)}</div>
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
              min="0.01"
              step="0.01"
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
          {loading ? "Selling..." : `Sell ${qty.toFixed(2)} Share${qty !== 1 ? "s" : ""}`}
        </button>
      </form>
    </div>
  );
}
