"use client";

import { useEffect, useState } from "react";
import { portfolio as portfolioApi, Holding } from "@/lib/api";
import { fmt } from "@/lib/format";

interface Props {
  accountId: string;
  onHoldingClick?: (holding: Holding) => void;
}

export default function HoldingsTable({ accountId, onHoldingClick }: Props) {
  const [holdings, setHoldings] = useState<Holding[]>([]);

  useEffect(() => {
    if (accountId) {
      portfolioApi.get(accountId).then((p) => setHoldings(p.holdings));
    }
  }, [accountId]);

  if (holdings.length === 0) {
    return (
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-8 text-center text-gray-500">
        No holdings yet. Place a trade to get started.
      </div>
    );
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-800 font-bold">Current Holdings</div>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-gray-500 text-xs uppercase text-left">
            <th className="px-4 py-2">Symbol</th>
            <th className="px-4 py-2">Shares</th>
            <th className="px-4 py-2">Avg Cost</th>
            <th className="px-4 py-2">Current</th>
            <th className="px-4 py-2">Value</th>
            <th className="px-4 py-2">P/L</th>
          </tr>
        </thead>
        <tbody>
          {holdings.map((h) => {
            const pnlColor = h.unrealized_pnl >= 0 ? "text-green-400" : "text-red-400";
            const sign = h.unrealized_pnl >= 0 ? "+" : "";
            return (
              <tr
                key={h.symbol}
                className={`border-t border-gray-800${onHoldingClick ? " cursor-pointer hover:bg-gray-800" : ""}`}
                onClick={onHoldingClick ? () => onHoldingClick(h) : undefined}
              >
                <td className="px-4 py-2 font-bold text-blue-400">{h.symbol}</td>
                <td className="px-4 py-2">{fmt(h.quantity)}</td>
                <td className="px-4 py-2">${fmt(h.avg_cost_basis)}</td>
                <td className="px-4 py-2">${fmt(h.current_price)}</td>
                <td className="px-4 py-2">${fmt(h.market_value)}</td>
                <td className={`px-4 py-2 ${pnlColor}`}>
                  {sign}${fmt(h.unrealized_pnl)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
