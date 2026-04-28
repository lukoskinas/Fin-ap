"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";
import SellDialog from "@/components/SellDialog";
import NewsWidget from "@/components/NewsWidget";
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
    <div>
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
      <NewsWidget accountId={accountId} />
    </div>
  );
}
