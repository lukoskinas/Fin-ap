"use client";

import Nav from "@/components/Nav";
import { AccountProvider, useAccount } from "@/lib/AccountContext";
import "./globals.css";

function InnerLayout({ children }: { children: React.ReactNode }) {
  const { accountId, setAccountId } = useAccount();
  return (
    <>
      <Nav selectedAccountId={accountId} onAccountChange={setAccountId} />
      <main className="p-6">{children}</main>
    </>
  );
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="bg-gray-950 text-white min-h-screen">
        <AccountProvider>
          <InnerLayout>{children}</InnerLayout>
        </AccountProvider>
      </body>
    </html>
  );
}
