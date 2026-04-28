import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import finnhub
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import NewsCache, PriceCache


class FinnhubClient:
    def __init__(self, api_key: str):
        self._client = finnhub.Client(api_key=api_key)

    def search(self, query: str) -> list[dict]:
        """Search for stock symbols. Returns [{symbol, description}]."""
        try:
            result = self._client.symbol_lookup(query)
        except Exception as e:
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e
        return [
            {"symbol": item["symbol"], "description": item["description"]}
            for item in result.get("result", [])
        ]

    def get_quote(self, symbol: str, db: Session) -> dict | None:
        """Get stock quote, using cache when fresh. Returns quote dict or None."""
        cached = self._get_cached_price(symbol, db)
        if cached is not None:
            return cached

        try:
            raw = self._client.quote(symbol)
        except Exception as e:
            stale = self._get_stale_price(symbol, db)
            if stale is not None:
                return stale
            if isinstance(e, finnhub.FinnhubRequestException) and "429" in str(e):
                raise HTTPException(
                    status_code=503,
                    detail="Finnhub rate limit exceeded. Try again shortly.",
                    headers={"Retry-After": "60"},
                ) from e
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e

        if raw.get("c", 0) == 0:
            return None

        quote = {
            "symbol": symbol,
            "price": Decimal(str(raw["c"])),
            "change": Decimal(str(raw.get("d", 0))),
            "percent_change": Decimal(str(raw.get("dp", 0))),
            "high": Decimal(str(raw.get("h", 0))),
            "low": Decimal(str(raw.get("l", 0))),
            "open": Decimal(str(raw.get("o", 0))),
            "previous_close": Decimal(str(raw.get("pc", 0))),
            "timestamp": raw.get("t", 0),
        }

        # Update cache in a separate session to avoid breaking caller's transaction
        self._update_cache(symbol, quote["price"])

        return quote

    def get_profile(self, symbol: str) -> dict | None:
        """Get company profile. Returns profile dict or None."""
        try:
            raw = self._client.company_profile2(symbol=symbol)
        except Exception as e:
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e
        if not raw.get("name"):
            return None
        return {
            "symbol": raw.get("ticker", symbol),
            "name": raw.get("name", ""),
            "sector": raw.get("finnhubIndustry", ""),
            "logo": raw.get("logo", ""),
            "currency": raw.get("currency", ""),
            "exchange": raw.get("exchange", ""),
        }

    def get_price(self, symbol: str, db: Session) -> Decimal | None:
        """Get just the current price for a symbol. Returns Decimal or None."""
        quote = self.get_quote(symbol, db)
        if quote is None:
            return None
        return quote["price"]

    def get_company_news(self, symbol: str, from_date: str, to_date: str) -> list[dict]:
        """Get company news for a symbol within a date range."""
        cache_key = f"company:{symbol}:{from_date}:{to_date}"
        cached = self._get_cached_news(cache_key)
        if cached is not None:
            return cached

        try:
            articles = self._client.company_news(symbol, _from=from_date, to=to_date)
        except finnhub.FinnhubRequestException as e:
            if "429" in str(e):
                raise HTTPException(
                    status_code=503,
                    detail="Finnhub rate limit exceeded. Try again shortly.",
                    headers={"Retry-After": "60"},
                ) from e
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e
        except Exception as e:
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e

        result = [
            {
                "headline": a.get("headline", ""),
                "summary": a.get("summary", ""),
                "source": a.get("source", ""),
                "url": a.get("url", ""),
                "image": a.get("image") or None,
                "datetime": a.get("datetime", 0),
                "related": a.get("related", symbol),
            }
            for a in articles
        ]

        self._update_news_cache(cache_key, result)
        return result

    def get_market_news(self, category: str = "general") -> list[dict]:
        """Get general market news."""
        cache_key = f"market:{category}"
        cached = self._get_cached_news(cache_key)
        if cached is not None:
            return cached

        try:
            articles = self._client.general_news(category)
        except finnhub.FinnhubRequestException as e:
            if "429" in str(e):
                raise HTTPException(
                    status_code=503,
                    detail="Finnhub rate limit exceeded. Try again shortly.",
                    headers={"Retry-After": "60"},
                ) from e
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e
        except Exception as e:
            raise HTTPException(status_code=503, detail="Finnhub API unavailable") from e

        result = [
            {
                "headline": a.get("headline", ""),
                "summary": a.get("summary", ""),
                "source": a.get("source", ""),
                "url": a.get("url", ""),
                "image": a.get("image") or None,
                "datetime": a.get("datetime", 0),
                "related": a.get("related", ""),
            }
            for a in articles
        ]

        self._update_news_cache(cache_key, result)
        return result

    def _get_cached_news(self, cache_key: str) -> list[dict] | None:
        """Return cached news if fresh, None otherwise."""
        cache_db = SessionLocal()
        try:
            cached = cache_db.query(NewsCache).filter(NewsCache.cache_key == cache_key).first()
            if cached is None:
                return None
            ttl = timedelta(seconds=settings.news_cache_ttl_seconds)
            now = datetime.now(timezone.utc)
            cached_time = cached.fetched_at
            if now - cached_time > ttl:
                return None
            return json.loads(cached.data)
        finally:
            cache_db.close()

    def _update_news_cache(self, cache_key: str, data: list[dict]) -> None:
        """Update news cache in its own session."""
        cache_db = SessionLocal()
        try:
            cached = cache_db.query(NewsCache).filter(NewsCache.cache_key == cache_key).first()
            now = datetime.now(timezone.utc)
            serialized = json.dumps(data)
            if cached:
                cached.data = serialized
                cached.fetched_at = now
            else:
                cache_db.add(NewsCache(cache_key=cache_key, data=serialized, fetched_at=now))
            cache_db.commit()
        except Exception:
            cache_db.rollback()
        finally:
            cache_db.close()

    def _get_cached_price(self, symbol: str, db: Session) -> dict | None:
        cached = db.query(PriceCache).filter(PriceCache.symbol == symbol).first()
        if cached is None:
            return None
        ttl = timedelta(seconds=settings.price_cache_ttl_seconds)
        now = datetime.now(timezone.utc)
        cached_time = cached.fetched_at.replace(tzinfo=timezone.utc) if cached.fetched_at.tzinfo is None else cached.fetched_at
        if now - cached_time > ttl:
            return None
        return {
            "symbol": symbol,
            "price": cached.price,
            "change": Decimal("0"),
            "percent_change": Decimal("0"),
            "high": Decimal("0"),
            "low": Decimal("0"),
            "open": Decimal("0"),
            "previous_close": Decimal("0"),
            "timestamp": int(cached_time.timestamp()),
        }

    def _get_stale_price(self, symbol: str, db: Session) -> dict | None:
        """Return cached price regardless of TTL — used as fallback on Finnhub failure."""
        cached = db.query(PriceCache).filter(PriceCache.symbol == symbol).first()
        if cached is None:
            return None
        cached_time = cached.fetched_at.replace(tzinfo=timezone.utc) if cached.fetched_at.tzinfo is None else cached.fetched_at
        return {
            "symbol": symbol,
            "price": cached.price,
            "change": Decimal("0"),
            "percent_change": Decimal("0"),
            "high": Decimal("0"),
            "low": Decimal("0"),
            "open": Decimal("0"),
            "previous_close": Decimal("0"),
            "timestamp": int(cached_time.timestamp()),
        }

    def _update_cache(self, symbol: str, price: Decimal) -> None:
        """Update price cache in its own session (does not interfere with caller's transaction)."""
        cache_db = SessionLocal()
        try:
            cached = cache_db.query(PriceCache).filter(PriceCache.symbol == symbol).first()
            now = datetime.now(timezone.utc)
            if cached:
                cached.price = price
                cached.fetched_at = now
            else:
                cache_db.add(PriceCache(symbol=symbol, price=price, fetched_at=now))
            cache_db.commit()
        finally:
            cache_db.close()
