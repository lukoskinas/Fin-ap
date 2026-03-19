"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";
import { useAccount } from "@/lib/AccountContext";

export default function Dashboard() {
  const { accountId } = useAccount();
  const [refreshKey, setRefreshKey] = useState(0);

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div className="flex gap-6">
      <div className="flex-1">
        <AccountSummary key={`summary-${refreshKey}`} accountId={accountId} />
        <HoldingsTable key={`holdings-${refreshKey}`} accountId={accountId} />
      </div>
      <TradeForm
        accountId={accountId}
        onTradeComplete={() => setRefreshKey((k) => k + 1)}
      />
    </div>
  );
}
