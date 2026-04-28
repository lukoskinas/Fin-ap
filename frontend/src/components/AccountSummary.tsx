"use client";

import { useEffect, useState } from "react";
import { accounts, AccountSummary as Summary } from "@/lib/api";
import { fmt } from "@/lib/format";
interface Props {
  accountId: string;
}

export default function AccountSummary({ accountId }: Props) {
  const [data, setData] = useState<Summary | null>(null);

  useEffect(() => {
    if (accountId) {
      accounts.summary(accountId).then(setData);
    }
  }, [accountId]);

  if (!data) return null;

  const totalValue = data.balance + data.portfolio_value;
  const pnlColor = data.total_pnl >= 0 ? "text-green-400" : "text-red-400";
  const pnlSign = data.total_pnl >= 0 ? "+" : "";

  return (
    <div className="grid grid-cols-3 gap-4 mb-6">
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-green-400 uppercase mb-1">Cash Balance</div>
        <div className="text-2xl text-white">${fmt(data.balance)}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-blue-400 uppercase mb-1">Portfolio Value</div>
        <div className="text-2xl text-white">${fmt(data.portfolio_value)}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-purple-400 uppercase mb-1">Total Value</div>
        <div className="text-2xl text-white">${fmt(totalValue)}</div>
        <div className={`text-sm mt-1 ${pnlColor}`}>
          {pnlSign}${fmt(data.total_pnl)} ({pnlSign}{fmt(data.total_pnl_percent)}%)
        </div>
      </div>
    </div>
  );
}
