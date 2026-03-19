"use client";

import { createContext, useContext, useState, ReactNode } from "react";

interface AccountContextType {
  accountId: string | null;
  setAccountId: (id: string) => void;
}

const AccountContext = createContext<AccountContextType>({
  accountId: null,
  setAccountId: () => {},
});

export function AccountProvider({ children }: { children: ReactNode }) {
  const [accountId, setAccountId] = useState<string | null>(null);
  return (
    <AccountContext.Provider value={{ accountId, setAccountId }}>
      {children}
    </AccountContext.Provider>
  );
}

export function useAccount() {
  return useContext(AccountContext);
}
