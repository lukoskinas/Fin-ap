const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = body.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((e: { msg?: string }) => e.msg).join("; ")
          : `Request failed: ${res.status}`;
    throw new Error(message);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

// --- Accounts ---

export interface Account {
  id: string;
  name: string;
  balance: number;
  initial_balance: number;
  created_at: string;
  updated_at: string;
}

export interface AccountListItem {
  id: string;
  name: string;
  balance: number;
  created_at: string;
}

export interface AccountSummary {
  id: string;
  name: string;
  balance: number;
  portfolio_value: number;
  total_pnl: number;
  total_pnl_percent: number;
}

export const accounts = {
  list: () => request<AccountListItem[]>("/api/accounts"),
  create: (name: string, initial_balance: number) =>
    request<Account>("/api/accounts", {
      method: "POST",
      body: JSON.stringify({ name, initial_balance }),
    }),
  get: (id: string) => request<Account>(`/api/accounts/${id}`),
  summary: (id: string) => request<AccountSummary>(`/api/accounts/${id}/summary`),
  delete: (id: string) => request<void>(`/api/accounts/${id}`, { method: "DELETE" }),
};

// --- Stocks ---

export interface StockSearchResult {
  symbol: string;
  description: string;
}

export interface StockQuote {
  symbol: string;
  price: number;
  change: number;
  percent_change: number;
  high: number;
  low: number;
  open: number;
  previous_close: number;
  timestamp: number;
}

export interface StockProfile {
  symbol: string;
  name: string;
  sector: string;
  logo: string;
  currency: string;
  exchange: string;
}

export const stocks = {
  search: (q: string) => request<StockSearchResult[]>(`/api/stocks/search?q=${encodeURIComponent(q)}`),
  quote: (symbol: string) => request<StockQuote>(`/api/stocks/${symbol}/quote`),
  profile: (symbol: string) => request<StockProfile>(`/api/stocks/${symbol}/profile`),
};

// --- Trades ---

export interface Trade {
  id: string;
  account_id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price_per_share: number;
  total_cost: number;
  amount?: number;
  created_at: string;
}

export interface TradeList {
  trades: Trade[];
  total: number;
}

export const trades = {
  place: (
    account_id: string,
    symbol: string,
    side: "BUY" | "SELL",
    opts: { quantity: number } | { amount: number },
  ) =>
    request<Trade>("/api/trades", {
      method: "POST",
      body: JSON.stringify({ account_id, symbol, side, ...opts }),
    }),
  list: (account_id: string, limit = 50, offset = 0) =>
    request<TradeList>(`/api/trades?account_id=${account_id}&limit=${limit}&offset=${offset}`),
};

// --- Portfolio ---

export interface Holding {
  symbol: string;
  quantity: number;
  avg_cost_basis: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
}

export interface Portfolio {
  holdings: Holding[];
  total_value: number;
}

export const portfolio = {
  get: (account_id: string) => request<Portfolio>(`/api/portfolio?account_id=${account_id}`),
};

// --- News ---

export interface NewsArticle {
  headline: string;
  summary: string;
  source: string;
  url: string;
  image: string | null;
  datetime: number;
  related: string;
  category: "company" | "market";
}

export interface NewsResponse {
  articles: NewsArticle[];
}

export const news = {
  portfolio: (accountId: string, fromDate?: string, toDate?: string, limit?: number) => {
    const params = new URLSearchParams();
    if (fromDate) params.set("from_date", fromDate);
    if (toDate) params.set("to_date", toDate);
    if (limit !== undefined) params.set("limit", String(limit));
    const qs = params.toString();
    return request<NewsResponse>(`/api/news/portfolio/${accountId}${qs ? `?${qs}` : ""}`);
  },
  market: (limit?: number) => {
    const params = new URLSearchParams();
    if (limit !== undefined) params.set("limit", String(limit));
    const qs = params.toString();
    return request<NewsResponse>(`/api/news/market${qs ? `?${qs}` : ""}`);
  },
  company: (symbol: string, fromDate?: string, toDate?: string, limit?: number) => {
    const params = new URLSearchParams();
    if (fromDate) params.set("from_date", fromDate);
    if (toDate) params.set("to_date", toDate);
    if (limit !== undefined) params.set("limit", String(limit));
    const qs = params.toString();
    return request<NewsResponse>(`/api/news/company/${symbol}${qs ? `?${qs}` : ""}`);
  },
};
