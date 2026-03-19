"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";

export default function Dashboard() {
  const [accountId, setAccountId] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Account ID is set by the layout's Nav component via URL or context
  // For now, read from localStorage as a simple bridge
  // This will be improved when we wire up the layout context

  return (
    <div className="flex gap-6">
      <div className="flex-1">
        {accountId ? (
          <>
            <AccountSummary key={`summary-${refreshKey}`} accountId={accountId} />
            <HoldingsTable key={`holdings-${refreshKey}`} accountId={accountId} />
          </>
        ) : (
          <p className="text-gray-500">Select or create an account to get started.</p>
        )}
      </div>
      {accountId && (
        <TradeForm
          accountId={accountId}
          onTradeComplete={() => setRefreshKey((k) => k + 1)}
        />
      )}
    </div>
  );
}
