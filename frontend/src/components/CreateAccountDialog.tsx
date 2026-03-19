"use client";

import { useState } from "react";
import { accounts } from "@/lib/api";

interface Props {
  onCreated: (id: string) => void;
}

export default function CreateAccountDialog({ onCreated }: Props) {
  const [name, setName] = useState("");
  const [balance, setBalance] = useState("100000");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const account = await accounts.create(name, parseFloat(balance));
      onCreated(account.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <form
        onSubmit={handleSubmit}
        className="bg-gray-900 border border-gray-700 rounded-lg p-6 w-full max-w-md"
      >
        <h2 className="text-xl font-bold text-white mb-4">Create Account</h2>
        <div className="mb-4">
          <label className="block text-sm text-gray-400 mb-1">Account Name</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-white"
            placeholder="My Trading Account"
          />
        </div>
        <div className="mb-4">
          <label className="block text-sm text-gray-400 mb-1">Starting Balance ($)</label>
          <input
            type="number"
            value={balance}
            onChange={(e) => setBalance(e.target.value)}
            required
            min="1"
            step="0.01"
            className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-white"
          />
        </div>
        {error && <p className="text-red-400 text-sm mb-4">{error}</p>}
        <button
          type="submit"
          disabled={loading}
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-2 px-4 rounded disabled:opacity-50"
        >
          {loading ? "Creating..." : "Create Account"}
        </button>
      </form>
    </div>
  );
}
