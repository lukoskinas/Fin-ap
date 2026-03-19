"use client";

import { useEffect, useState } from "react";
import { accounts, AccountSummary as Summary } from "@/lib/api";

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

  const pnlColor = data.total_pnl >= 0 ? "text-green-400" : "text-red-400";
  const pnlSign = data.total_pnl >= 0 ? "+" : "";

  return (
    <div className="grid grid-cols-3 gap-4 mb-6">
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-green-400 uppercase mb-1">Cash Balance</div>
        <div className="text-2xl text-white">${data.balance.toLocaleString()}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-blue-400 uppercase mb-1">Portfolio Value</div>
        <div className="text-2xl text-white">${data.portfolio_value.toLocaleString()}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-green-400 uppercase mb-1">Total P/L</div>
        <div className={`text-2xl ${pnlColor}`}>
          {pnlSign}${data.total_pnl.toLocaleString()}{" "}
          <span className="text-sm">({pnlSign}{data.total_pnl_percent.toFixed(2)}%)</span>
        </div>
      </div>
    </div>
  );
}
