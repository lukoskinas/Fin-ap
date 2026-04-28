"use client";

import { useEffect, useRef, useState } from "react";
import { useAccount } from "@/lib/AccountContext";
import {
  news,
  stocks,
  NewsArticle,
  StockQuote,
  StockProfile,
} from "@/lib/api";
import { fmt } from "@/lib/format";

const DATE_RANGES = [
  { label: "24h", days: 1 },
  { label: "7d", days: 7 },
  { label: "30d", days: 30 },
] as const;

function timeAgo(unixTimestamp: number): string {
  const seconds = Math.floor(Date.now() / 1000 - unixTimestamp);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

function formatDate(daysAgo: number): string {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  return d.toISOString().split("T")[0];
}

type Tab = "portfolio" | "market" | "search";

export default function NewsPage() {
  const { accountId } = useAccount();
  const [tab, setTab] = useState<Tab>("portfolio");
  const [rangeDays, setRangeDays] = useState(7);
  const [articles, setArticles] = useState<NewsArticle[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchSymbol, setSearchSymbol] = useState<string | null>(null);
  const [searchProfile, setSearchProfile] = useState<StockProfile | null>(null);
  const [searchQuote, setSearchQuote] = useState<StockQuote | null>(null);
  const searchTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);
  const searchAbort = useRef<AbortController | null>(null);

  // Fetch news based on current tab
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const fromDate = formatDate(rangeDays);
    const toDate = formatDate(0);

    let promise: Promise<{ articles: NewsArticle[] }>;

    if (tab === "portfolio" && accountId) {
      promise = news.portfolio(accountId, fromDate, toDate);
    } else if (tab === "market") {
      promise = news.market();
    } else if (tab === "search" && searchSymbol) {
      promise = news.company(searchSymbol, fromDate, toDate);
    } else {
      setArticles([]);
      setLoading(false);
      return;
    }

    promise
      .then((res) => {
        if (!cancelled) setArticles(res.articles);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tab, rangeDays, accountId, searchSymbol, refreshKey]);

  // Auto-refresh every 30 minutes
  useEffect(() => {
    const interval = setInterval(() => {
      setRefreshKey((k) => k + 1);
    }, 30 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  // Clean up searchTimeout on unmount
  useEffect(() => {
    return () => {
      if (searchTimeout.current) clearTimeout(searchTimeout.current);
    };
  }, []);

  // Debounced search
  function handleSearchInput(value: string) {
    setSearchQuery(value);
    if (searchTimeout.current) clearTimeout(searchTimeout.current);
    if (!value.trim()) {
      setSearchSymbol(null);
      setSearchProfile(null);
      setSearchQuote(null);
      return;
    }
    searchTimeout.current = setTimeout(async () => {
      if (searchAbort.current) searchAbort.current.abort();
      searchAbort.current = new AbortController();
      const currentAbort = searchAbort.current;

      const symbol = value.trim().toUpperCase();
      setTab("search");
      setSearchSymbol(symbol);
      try {
        const [profile, quote] = await Promise.all([
          stocks.profile(symbol).catch(() => null),
          stocks.quote(symbol).catch(() => null),
        ]);
        if (!currentAbort.signal.aborted) {
          setSearchProfile(profile);
          setSearchQuote(quote);
        }
      } catch {
        if (!currentAbort.signal.aborted) {
          setSearchProfile(null);
          setSearchQuote(null);
        }
      }
    }, 300);
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: "portfolio", label: "My Portfolio" },
    { key: "market", label: "Market" },
    { key: "search", label: "Search" },
  ];

  return (
    <div className="max-w-4xl mx-auto">
      {/* Search bar */}
      <div className="mb-4">
        <input
          type="text"
          placeholder="Search any ticker..."
          value={searchQuery}
          onChange={(e) => handleSearchInput(e.target.value)}
          className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm text-white placeholder-gray-500"
        />
      </div>

      {/* Tabs + Date Range */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex gap-1 bg-gray-900 rounded-lg p-1">
          {tabs.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`px-3 py-1.5 text-sm rounded-md transition-colors ${
                tab === t.key
                  ? "bg-gray-700 text-white"
                  : "text-gray-400 hover:text-gray-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        {tab !== "market" && (
          <div className="flex gap-1">
            {DATE_RANGES.map((r) => (
              <button
                key={r.label}
                onClick={() => setRangeDays(r.days)}
                className={`px-2 py-1 text-xs rounded ${
                  rangeDays === r.days
                    ? "bg-blue-600 text-white"
                    : "bg-gray-800 text-gray-400 hover:text-gray-200"
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Search profile header */}
      {tab === "search" && searchProfile && searchQuote && (
        <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 mb-4 flex items-center gap-4">
          {searchProfile.logo && (
            <img
              src={searchProfile.logo}
              alt={searchProfile.name}
              className="w-10 h-10 rounded"
            />
          )}
          <div>
            <p className="text-white font-semibold">
              {searchProfile.name}{" "}
              <span className="text-gray-400 font-normal">({searchProfile.symbol})</span>
            </p>
            <p className="text-sm">
              <span className="text-white">${fmt(searchQuote.price)}</span>{" "}
              <span
                className={searchQuote.change >= 0 ? "text-green-400" : "text-red-400"}
              >
                {searchQuote.change >= 0 ? "+" : ""}
                {searchQuote.change.toFixed(2)} ({searchQuote.percent_change.toFixed(2)}%)
              </span>
            </p>
          </div>
        </div>
      )}

      {/* Content */}
      {loading && (
        <div className="space-y-4">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="bg-gray-900 border border-gray-800 rounded-lg p-4 animate-pulse">
              <div className="flex gap-4">
                <div className="w-24 h-16 bg-gray-800 rounded shrink-0" />
                <div className="flex-1 space-y-2">
                  <div className="h-4 bg-gray-800 rounded w-3/4" />
                  <div className="h-3 bg-gray-800 rounded w-full" />
                  <div className="h-3 bg-gray-800 rounded w-1/2" />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="bg-red-900/30 border border-red-800 rounded-lg p-4 text-red-300">
          <p>{error}</p>
          <button
            onClick={() => setRefreshKey((k) => k + 1)}
            className="text-sm text-red-400 hover:text-red-300 mt-2"
          >
            Try again
          </button>
        </div>
      )}

      {!loading && !error && articles.length === 0 && !(tab === "portfolio" && !accountId) && (
        <p className="text-gray-500 text-center py-12">No news found.</p>
      )}

      {!loading && !error && articles.length > 0 && (
        <div className="space-y-3">
          {articles.map((article) => (
            <a
              key={`${article.url}-${article.related}`}
              href={article.url}
              target="_blank"
              rel="noopener noreferrer"
              className="block bg-gray-900 border border-gray-800 rounded-lg p-4 hover:border-gray-700 transition-colors"
            >
              <div className="flex gap-4">
                {article.image ? (
                  <img
                    src={article.image}
                    alt=""
                    className="w-24 h-16 object-cover rounded shrink-0"
                  />
                ) : (
                  <div className="w-24 h-16 bg-gray-800 rounded shrink-0 flex items-center justify-center text-gray-600 text-xs">
                    No image
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-gray-100 line-clamp-1">
                    {article.headline}
                  </p>
                  <p className="text-xs text-gray-400 mt-1 line-clamp-2">
                    {article.summary}
                  </p>
                  <div className="flex items-center gap-2 mt-2">
                    {article.related && (
                      <span className="text-xs px-1.5 py-0.5 rounded bg-green-900/50 text-green-400 font-mono">
                        {article.related}
                      </span>
                    )}
                    <span className="text-xs text-gray-500">
                      {article.source} · {timeAgo(article.datetime)}
                    </span>
                  </div>
                </div>
              </div>
            </a>
          ))}
        </div>
      )}

      {/* No account selected message for portfolio tab */}
      {tab === "portfolio" && !accountId && (
        <p className="text-gray-500 text-center py-12">
          Select an account to see portfolio news.
        </p>
      )}
    </div>
  );
}
