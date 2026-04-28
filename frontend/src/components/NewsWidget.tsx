"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { news, NewsArticle } from "@/lib/api";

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

interface Props {
  accountId: string;
}

export default function NewsWidget({ accountId }: Props) {
  const [articles, setArticles] = useState<NewsArticle[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    news
      .portfolio(accountId, undefined, undefined, 3)
      .then((res) => { if (!cancelled) setArticles(res.articles); })
      .catch(() => { if (!cancelled) setArticles([]); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [accountId]);

  if (loading) {
    return (
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 mt-6">
        <h3 className="text-sm font-semibold text-gray-400 mb-3">Latest News</h3>
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-5 bg-gray-800 rounded animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (articles.length === 0) return null;

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg p-4 mt-6">
      <h3 className="text-sm font-semibold text-gray-400 mb-3">Latest News</h3>
      <div className="space-y-3">
        {articles.map((article) => (
          <a
            key={`${article.url}-${article.related}`}
            href={article.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-start gap-3 group"
          >
            {article.related && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-green-900/50 text-green-400 font-mono shrink-0 mt-0.5">
                {article.related}
              </span>
            )}
            <div className="min-w-0 flex-1">
              <p className="text-sm text-gray-200 group-hover:text-white truncate">
                {article.headline}
              </p>
              <p className="text-xs text-gray-500">
                {article.source} · {timeAgo(article.datetime)}
              </p>
            </div>
          </a>
        ))}
      </div>
      <Link href="/news" className="block text-xs text-blue-400 hover:text-blue-300 mt-3">
        View all news →
      </Link>
    </div>
  );
}
