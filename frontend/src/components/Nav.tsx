"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { accounts, AccountListItem } from "@/lib/api";
import CreateAccountDialog from "./CreateAccountDialog";

interface AccountWithValue extends AccountListItem {
  totalValue?: number;
}

interface Props {
  selectedAccountId: string | null;
  onAccountChange: (id: string) => void;
}

export default function Nav({ selectedAccountId, onAccountChange }: Props) {
  const [accountList, setAccountList] = useState<AccountWithValue[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  function loadList() {
    accounts.list().then((list) => {
      setAccountList(list);
      list.forEach((a) => {
        accounts.summary(a.id).then((s) => {
          setAccountList((prev) =>
            prev.map((item) =>
              item.id === a.id ? { ...item, totalValue: s.balance + s.portfolio_value } : item
            )
          );
        });
      });
    });
  }

  useEffect(() => {
    accounts.list().then((list) => {
      setAccountList(list);
      if (!selectedAccountId && list.length > 0) {
        onAccountChange(list[0].id);
      } else if (list.length === 0) {
        setShowCreate(true);
      }
      list.forEach((a) => {
        accounts.summary(a.id).then((s) => {
          setAccountList((prev) =>
            prev.map((item) =>
              item.id === a.id ? { ...item, totalValue: s.balance + s.portfolio_value } : item
            )
          );
        });
      });
    });
  }, []);

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  function handleCreated(id: string) {
    setShowCreate(false);
    accounts.list().then((list) => {
      setAccountList(list);
      onAccountChange(id);
      list.forEach((a) => {
        accounts.summary(a.id).then((s) => {
          setAccountList((prev) =>
            prev.map((item) =>
              item.id === a.id ? { ...item, totalValue: s.balance + s.portfolio_value } : item
            )
          );
        });
      });
    });
  }

  const selected = accountList.find((a) => a.id === selectedAccountId);

  function fmt(value: number) {
    return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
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
          <div className="relative" ref={dropdownRef}>
            <button
              onClick={() => setIsOpen((o) => !o)}
              className="bg-gray-800 border border-gray-600 rounded px-3 py-1.5 text-sm text-white flex items-center gap-2 hover:bg-gray-700 transition-colors"
            >
              {selected
                ? `${selected.name} ($${fmt(selected.totalValue ?? selected.balance)})`
                : "Select account"}
              <span className="text-gray-400 text-xs">{isOpen ? "▴" : "▾"}</span>
            </button>
            {isOpen && (
              <div className="absolute right-0 mt-1 bg-gray-800 border border-gray-600 rounded shadow-xl z-50 min-w-full whitespace-nowrap flex flex-col">
                {accountList.map((a) => (
                  <button
                    key={a.id}
                    onClick={() => { onAccountChange(a.id); setIsOpen(false); }}
                    className={`w-full text-left px-3 py-2 text-sm hover:bg-gray-700 transition-colors first:rounded-t last:rounded-b ${
                      a.id === selectedAccountId ? "text-blue-400" : "text-white"
                    }`}
                  >
                    {a.name}
                    <span className="ml-2 text-gray-400">${fmt(a.totalValue ?? a.balance)}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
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
