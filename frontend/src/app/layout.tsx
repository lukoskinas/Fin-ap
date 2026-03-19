"use client";

import { useState } from "react";
import Nav from "@/components/Nav";
import "./globals.css";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const [accountId, setAccountId] = useState<string | null>(null);

  return (
    <html lang="en" className="dark">
      <body className="bg-gray-950 text-white min-h-screen">
        <Nav selectedAccountId={accountId} onAccountChange={setAccountId} />
        <main className="p-6">{children}</main>
      </body>
    </html>
  );
}
