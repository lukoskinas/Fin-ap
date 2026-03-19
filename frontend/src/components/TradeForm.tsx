"use client";

import { useState, useEffect } from "react";
import { stocks, trades, StockSearchResult, StockQuote } from "@/lib/api";

interface Props {
  accountId: string;
  onTradeComplete: () => void;
}

export default function TradeForm({ accountId, onTradeComplete }: Props) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<StockSearchResult[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState("");
  const [quote, setQuote] = useState<StockQuote | null>(null);
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [quantity, setQuantity] = useState("1");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (query.length < 1) {
      setResults([]);
      return;
    }
    const timer = setTimeout(() => {
      stocks.search(query).then(setResults).catch(() => setResults([]));
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);

  function selectSymbol(symbol: string) {
    setSelectedSymbol(symbol);
    setQuery(symbol);
    setResults([]);
    stocks.quote(symbol).then(setQuote).catch(() => setQuote(null));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSymbol || !quote) return;
    setError("");
    setLoading(true);
    try {
      await trades.place(accountId, selectedSymbol, side, parseInt(quantity));
      onTradeComplete();
      setSelectedSymbol("");
      setQuery("");
      setQuote(null);
      setQuantity("1");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Trade failed");
    } finally {
      setLoading(false);
    }
  }

  const estimatedTotal = quote ? quote.price * parseInt(quantity || "0") : 0;

  return (
    <form onSubmit={handleSubmit} className="bg-gray-950 border-l border-gray-800 p-5 w-72 shrink-0">
      <h3 className="font-bold text-white mb-4">Place Trade</h3>

      <div className="mb-3 relative">
        <label className="block text-xs text-gray-500 uppercase mb-1">Symbol</label>
        <input
          type="text"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setSelectedSymbol("");
            setQuote(null);
          }}
          placeholder="Search stocks..."
          className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm text-white"
        />
        {results.length > 0 && (
          <ul className="absolute z-10 w-full bg-gray-800 border border-gray-600 rounded mt-1 max-h-40 overflow-y-auto">
            {results.slice(0, 5).map((r) => (
              <li
                key={r.symbol}
                onClick={() => selectSymbol(r.symbol)}
                className="px-3 py-2 text-sm hover:bg-gray-700 cursor-pointer"
              >
                <span className="font-bold">{r.symbol}</span>{" "}
                <span className="text-gray-400">{r.description}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mb-3">
        <label className="block text-xs text-gray-500 uppercase mb-1">Side</label>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setSide("BUY")}
            className={`flex-1 py-2 rounded text-sm font-bold ${
              side === "BUY"
                ? "bg-green-900 border border-green-500 text-green-400"
                : "bg-gray-800 border border-gray-600 text-gray-400"
            }`}
          >
            BUY
          </button>
          <button
            type="button"
            onClick={() => setSide("SELL")}
            className={`flex-1 py-2 rounded text-sm font-bold ${
              side === "SELL"
                ? "bg-red-900 border border-red-500 text-red-400"
                : "bg-gray-800 border border-gray-600 text-gray-400"
            }`}
          >
            SELL
          </button>
        </div>
      </div>

      <div className="mb-3">
        <label className="block text-xs text-gray-500 uppercase mb-1">Quantity</label>
        <input
          type="number"
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
          min="1"
          className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm text-white"
        />
      </div>

      {quote && (
        <div className="mb-4 bg-gray-800 rounded p-3 text-sm">
          <div className="flex justify-between text-gray-400">
            <span>Price</span>
            <span className="text-white">${quote.price.toFixed(2)}</span>
          </div>
          <div className="flex justify-between font-bold mt-1">
            <span>Est. Total</span>
            <span className="text-white">${estimatedTotal.toFixed(2)}</span>
          </div>
        </div>
      )}

      {error && <p className="text-red-400 text-sm mb-3">{error}</p>}

      <button
        type="submit"
        disabled={!selectedSymbol || !quote || loading}
        className={`w-full py-2 rounded font-bold text-sm disabled:opacity-50 ${
          side === "BUY"
            ? "bg-green-600 hover:bg-green-700 text-white"
            : "bg-red-600 hover:bg-red-700 text-white"
        }`}
      >
        {loading ? "Placing..." : `Place ${side} Order`}
      </button>
    </form>
  );
}
