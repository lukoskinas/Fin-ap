"use client";

import HoldingsTable from "@/components/HoldingsTable";
import AccountSummary from "@/components/AccountSummary";
import { useAccount } from "@/lib/AccountContext";

export default function PortfolioPage() {
  const { accountId } = useAccount();

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Portfolio</h1>
      <AccountSummary accountId={accountId} />
      <HoldingsTable accountId={accountId} />
    </div>
  );
}
