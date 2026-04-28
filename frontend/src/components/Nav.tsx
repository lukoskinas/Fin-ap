"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { accounts, AccountListItem } from "@/lib/api";
import CreateAccountDialog from "./CreateAccountDialog";

interface Props {
  selectedAccountId: string | null;
  onAccountChange: (id: string) => void;
}

export default function Nav({ selectedAccountId, onAccountChange }: Props) {
  const [accountList, setAccountList] = useState<AccountListItem[]>([]);
  const [showCreate, setShowCreate] = useState(false);

  useEffect(() => {
    accounts.list().then((list) => {
      setAccountList(list);
      if (!selectedAccountId && list.length > 0) {
        onAccountChange(list[0].id);
      } else if (list.length === 0) {
        setShowCreate(true);
      }
    });
  }, []);

  const selected = accountList.find((a) => a.id === selectedAccountId);

  function handleCreated(id: string) {
    setShowCreate(false);
    accounts.list().then((list) => {
      setAccountList(list);
      onAccountChange(id);
    });
  }

  return (
    <>
      <nav className="bg-gray-950 border-b border-gray-800 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <span className="text-blue-500 font-bold text-lg">Fin-ap</span>
          <div className="flex gap-4 text-sm">
            <Link href="/" className="text-gray-300 hover:text-white">
              Dashboard
            </Link>
            <Link href="/portfolio" className="text-gray-300 hover:text-white">
              Portfolio
            </Link>
            <Link href="/history" className="text-gray-300 hover:text-white">
              Trade History
            </Link>
            <Link href="/news" className="text-gray-300 hover:text-white">
              News
            </Link>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={selectedAccountId || ""}
            onChange={(e) => onAccountChange(e.target.value)}
            className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-sm text-white"
          >
            {accountList.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} (${a.balance.toLocaleString()})
              </option>
            ))}
          </select>
          <button
            onClick={() => setShowCreate(true)}
            className="text-sm text-blue-400 hover:text-blue-300"
          >
            + New
          </button>
        </div>
      </nav>
      {showCreate && <CreateAccountDialog onCreated={handleCreated} />}
    </>
  );
}
