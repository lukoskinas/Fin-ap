from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.main import app

TEST_DATABASE_URL = "postgresql://finap:finap@localhost:5432/finap_test"

engine = create_engine(TEST_DATABASE_URL)
TestSession = sessionmaker(bind=engine)


class MockFinnhubClient:
    """Mock Finnhub client for tests. No real API calls."""

    # Symbols that simulate "not found" on the exchange
    _not_found: frozenset[str] = frozenset({"ZZZZ"})

    def search(self, query: str) -> list[dict]:
        if "apple" in query.lower():
            return [{"symbol": "AAPL", "description": "Apple Inc"}]
        return []

    def get_quote(self, symbol: str, db) -> dict | None:
        if symbol in self._not_found:
            return None
        prices = {"AAPL": Decimal("182.50"), "MSFT": Decimal("416.40")}
        price = prices.get(symbol, Decimal("100.00"))
        return {
            "symbol": symbol,
            "price": price,
            "change": Decimal("1.50"),
            "percent_change": Decimal("0.83"),
            "high": price + Decimal("2"),
            "low": price - Decimal("2"),
            "open": price - Decimal("1"),
            "previous_close": price - Decimal("1.50"),
            "timestamp": 1700000000,
        }

    def get_profile(self, symbol: str) -> dict | None:
        profiles = {
            "AAPL": {
                "symbol": "AAPL",
                "name": "Apple Inc",
                "sector": "Technology",
                "logo": "https://example.com/aapl.png",
                "currency": "USD",
                "exchange": "NASDAQ",
            }
        }
        return profiles.get(symbol)

    def get_price(self, symbol: str, db) -> Decimal | None:
        quote = self.get_quote(symbol, db)
        if quote is None:
            return None
        return quote["price"]

    def get_company_news(self, symbol: str, from_date: str, to_date: str) -> list[dict]:
        news = {
            "AAPL": [
                {
                    "headline": "Apple releases new product",
                    "summary": "Apple Inc announced a new product line today.",
                    "source": "Reuters",
                    "url": "https://example.com/apple-news",
                    "image": "https://example.com/apple.jpg",
                    "datetime": 1700000000,
                    "related": "AAPL",
                },
            ],
            "MSFT": [
                {
                    "headline": "Microsoft Azure growth beats estimates",
                    "summary": "Microsoft reported strong cloud revenue.",
                    "source": "CNBC",
                    "url": "https://example.com/msft-news",
                    "image": None,
                    "datetime": 1700000100,
                    "related": "MSFT",
                },
            ],
        }
        return [dict(a) for a in news.get(symbol, [])]

    def get_market_news(self, category: str = "general") -> list[dict]:
        articles = [
            {
                "headline": "Fed holds rates steady",
                "summary": "The Federal Reserve held interest rates unchanged.",
                "source": "Bloomberg",
                "url": "https://example.com/fed-news",
                "image": "https://example.com/fed.jpg",
                "datetime": 1700000200,
                "related": "",
            },
        ]
        return [dict(a) for a in articles]


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_finnhub] = lambda: MockFinnhubClient()
    yield TestClient(app)
    app.dependency_overrides.clear()
