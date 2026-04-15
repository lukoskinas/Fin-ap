"use client";

import { useEffect, useState } from "react";
import { trades as tradesApi, Trade } from "@/lib/api";
import { useAccount } from "@/lib/AccountContext";
import { fmt } from "@/lib/format";

export default function HistoryPage() {
  const { accountId } = useAccount();
  const [tradeList, setTradeList] = useState<Trade[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const limit = 20;

  useEffect(() => {
    if (accountId) {
      tradesApi.list(accountId, limit, offset).then((data) => {
        setTradeList(data.trades);
        setTotal(data.total);
      });
    }
  }, [accountId, offset]);

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Trade History</h1>
      {tradeList.length === 0 ? (
        <p className="text-gray-500">No trades yet.</p>
      ) : (
        <>
          <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-xs uppercase text-left">
                  <th className="px-4 py-2">Date</th>
                  <th className="px-4 py-2">Symbol</th>
                  <th className="px-4 py-2">Side</th>
                  <th className="px-4 py-2">Qty</th>
                  <th className="px-4 py-2">Price</th>
                  <th className="px-4 py-2">Total</th>
                </tr>
              </thead>
              <tbody>
                {tradeList.map((t) => (
                  <tr key={t.id} className="border-t border-gray-800">
                    <td className="px-4 py-2 text-gray-400">
                      {new Date(t.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-2 font-bold text-blue-400">{t.symbol}</td>
                    <td
                      className={`px-4 py-2 font-bold ${
                        t.side === "BUY" ? "text-green-400" : "text-red-400"
                      }`}
                    >
                      {t.side}
                    </td>
                    <td className="px-4 py-2">{t.quantity}</td>
                    <td className="px-4 py-2">${fmt(t.price_per_share)}</td>
                    <td className="px-4 py-2">${fmt(t.total_cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex justify-between mt-4 text-sm">
            <button
              onClick={() => setOffset(Math.max(0, offset - limit))}
              disabled={offset === 0}
              className="text-blue-400 disabled:text-gray-600"
            >
              Previous
            </button>
            <span className="text-gray-500">
              {offset + 1}-{Math.min(offset + limit, total)} of {total}
            </span>
            <button
              onClick={() => setOffset(offset + limit)}
              disabled={offset + limit >= total}
              className="text-blue-400 disabled:text-gray-600"
            >
              Next
            </button>
          </div>
        </>
      )}
    </div>
  );
}
