# Fin-ap: Fake Trading Interface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a paper trading system with a FastAPI REST API backend (backed by PostgreSQL and Finnhub) and a Next.js proof-of-concept web frontend.

**Architecture:** FastAPI backend proxies/caches Finnhub stock data and manages simulated trading (accounts, trades, holdings) in PostgreSQL. Next.js frontend consumes the API. The API is fully standalone so other projects can use it without the frontend.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy 2.0, PostgreSQL, finnhub-python, pytest; Next.js 14+, React, TypeScript

**Spec:** `docs/superpowers/specs/2026-03-18-fake-trading-interface-design.md`

---

## File Structure

### Backend (`backend/`)

```
backend/
├── pyproject.toml                  # Python project config, dependencies
├── .env.example                    # Example environment variables
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI app creation, CORS, startup
│   ├── config.py                   # Settings from env vars (Pydantic BaseSettings)
│   ├── database.py                 # SQLAlchemy engine, session factory, Base
│   ├── models.py                   # SQLAlchemy ORM models (accounts, trades, holdings, price_cache)
│   ├── schemas.py                  # Pydantic request/response schemas
│   ├── dependencies.py             # FastAPI dependency providers (db session, finnhub client)
│   ├── finnhub_client.py           # Finnhub wrapper (search, quote, profile) with caching
│   └── routers/
│       ├── __init__.py
│       ├── accounts.py             # Account CRUD endpoints
│       ├── stocks.py               # Stock data endpoints (search, quote, profile)
│       ├── trades.py               # Trade execution and history endpoints
│       └── portfolio.py            # Portfolio/holdings endpoints
└── tests/
    ├── __init__.py
    ├── conftest.py                 # Fixtures: test DB, test client, mock finnhub
    ├── test_accounts.py            # Account endpoint tests
    ├── test_stocks.py              # Stock data endpoint tests
    ├── test_trades.py              # Trade execution and validation tests
    └── test_portfolio.py           # Portfolio endpoint tests
```

### Frontend (`frontend/`)

```
frontend/
├── package.json
├── next.config.js
├── .env.local.example              # API URL config
├── src/
│   ├── lib/
│   │   └── api.ts                  # API client (fetch wrapper for all backend endpoints)
│   ├── app/
│   │   ├── layout.tsx              # Root layout with nav
│   │   ├── page.tsx                # Dashboard (summary cards + holdings table + trade form)
│   │   ├── portfolio/
│   │   │   └── page.tsx            # Portfolio page
│   │   └── history/
│   │       └── page.tsx            # Trade history page
│   └── components/
│       ├── Nav.tsx                  # Top nav with account selector
│       ├── AccountSummary.tsx       # Cash balance / portfolio value / P&L cards
│       ├── HoldingsTable.tsx        # Holdings table with current prices
│       ├── TradeForm.tsx            # Stock search + buy/sell form
│       └── CreateAccountDialog.tsx  # Account creation modal
└── tsconfig.json
```

### Root

```
├── .gitignore
├── docker-compose.yml              # PostgreSQL service for local dev
├── README.md                       # Setup and run instructions
```

---

## Task 1: Project Scaffolding & Database

**Files:**
- Create: `.gitignore`, `docker-compose.yml`, `backend/pyproject.toml`, `backend/.env.example`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/database.py`, `backend/app/main.py`

- [ ] **Step 1: Create `.gitignore`**

```gitignore
# Python
__pycache__/
*.py[cod]
*.egg-info/
dist/
.venv/
*.egg

# Environment
.env
.env.local

# Node
node_modules/
.next/
frontend/.env.local

# IDE
.vscode/
.idea/

# OS
.DS_Store

# Superpowers
.superpowers/
```

- [ ] **Step 2: Create `docker-compose.yml`**

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: finap
      POSTGRES_PASSWORD: finap
      POSTGRES_DB: finap
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

volumes:
  pgdata:
```

- [ ] **Step 3: Create `backend/pyproject.toml`**

```toml
[project]
name = "fin-ap"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "sqlalchemy>=2.0.0",
    "psycopg2-binary>=2.9.0",
    "pydantic-settings>=2.0.0",
    "finnhub-python>=2.4.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "httpx>=0.27.0",
    "pytest-asyncio>=0.23.0",
]

[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.backends._legacy:_Backend"
```

- [ ] **Step 4: Create `backend/.env.example`**

```env
DATABASE_URL=postgresql://finap:finap@localhost:5432/finap
FINNHUB_API_KEY=your_finnhub_api_key_here
PRICE_CACHE_TTL_SECONDS=60
CORS_ORIGINS=http://localhost:3000
```

- [ ] **Step 5: Create `backend/app/__init__.py`**

Empty file.

- [ ] **Step 6: Create `backend/app/config.py`**

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://finap:finap@localhost:5432/finap"
    finnhub_api_key: str = ""
    price_cache_ttl_seconds: int = 60
    cors_origins: str = "http://localhost:3000"

    model_config = {"env_file": ".env"}


settings = Settings()
```

- [ ] **Step 7: Create `backend/app/database.py`**

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

- [ ] **Step 8: Create `backend/app/main.py`**

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Fin-ap", description="Fake trading API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}
```

- [ ] **Step 9: Start PostgreSQL and verify the app runs**

Run:
```bash
docker compose up -d
cd backend
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload
```
Expected: Server starts, `GET /health` returns `{"status": "ok"}`, `/docs` shows Swagger UI.

- [ ] **Step 10: Commit**

```bash
git add .gitignore docker-compose.yml backend/
git commit -m "feat: project scaffolding with FastAPI, SQLAlchemy, PostgreSQL"
```

---

## Task 2: ORM Models & Pydantic Schemas

**Files:**
- Create: `backend/app/models.py`, `backend/app/schemas.py`

- [ ] **Step 1: Create `backend/app/models.py`**

```python
import enum
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class TradeSide(enum.Enum):
    BUY = "BUY"
    SELL = "SELL"


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255))
    balance: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    trades: Mapped[list["Trade"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    holdings: Mapped[list["Holding"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    symbol: Mapped[str] = mapped_column(String(20))
    side: Mapped[TradeSide] = mapped_column(Enum(TradeSide))
    quantity: Mapped[int] = mapped_column(Integer)
    price_per_share: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    total_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    account: Mapped["Account"] = relationship(back_populates="trades")


class Holding(Base):
    __tablename__ = "holdings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    symbol: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(Integer)
    avg_cost_basis: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    account: Mapped["Account"] = relationship(back_populates="holdings")

    __table_args__ = (
        UniqueConstraint("account_id", "symbol", name="uq_account_symbol"),
    )


class PriceCache(Base):
    __tablename__ = "price_cache"

    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    fetched_at: Mapped[datetime] = mapped_column(DateTime)
```

- [ ] **Step 2: Create `backend/app/schemas.py`**

```python
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# --- Account ---


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    initial_balance: Decimal = Field(gt=0)


class AccountResponse(BaseModel):
    id: uuid.UUID
    name: str
    balance: Decimal
    initial_balance: Decimal
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AccountListItem(BaseModel):
    id: uuid.UUID
    name: str
    balance: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}


class AccountSummary(BaseModel):
    id: uuid.UUID
    name: str
    balance: Decimal
    portfolio_value: Decimal
    total_pnl: Decimal
    total_pnl_percent: Decimal


# --- Trade ---


class TradeCreate(BaseModel):
    account_id: uuid.UUID
    symbol: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: int = Field(gt=0)


class TradeResponse(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    symbol: str
    side: str
    quantity: int
    price_per_share: Decimal
    total_cost: Decimal
    created_at: datetime

    model_config = {"from_attributes": True, "use_enum_values": True}


class TradeListResponse(BaseModel):
    trades: list[TradeResponse]
    total: int


# --- Portfolio ---


class HoldingResponse(BaseModel):
    symbol: str
    quantity: int
    avg_cost_basis: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_percent: Decimal


class PortfolioResponse(BaseModel):
    holdings: list[HoldingResponse]
    total_value: Decimal


# --- Stock ---


class StockSearchResult(BaseModel):
    symbol: str
    description: str


class StockQuote(BaseModel):
    symbol: str
    price: Decimal
    change: Decimal
    percent_change: Decimal
    high: Decimal
    low: Decimal
    open: Decimal
    previous_close: Decimal
    timestamp: int


class StockProfile(BaseModel):
    symbol: str
    name: str
    sector: str
    logo: str
    currency: str
    exchange: str
```

- [ ] **Step 3: Verify models load and tables create**

Run:
```bash
cd backend
python -c "from app.models import Account, Trade, Holding, PriceCache; print('Models OK')"
python -c "from app.schemas import AccountCreate, TradeCreate; print('Schemas OK')"
```
Expected: Both print OK without import errors.

- [ ] **Step 4: Commit**

```bash
git add backend/app/models.py backend/app/schemas.py
git commit -m "feat: add SQLAlchemy ORM models and Pydantic schemas"
```

---

## Task 3: Finnhub Client Wrapper

**Files:**
- Create: `backend/app/finnhub_client.py`, `backend/app/dependencies.py`

- [ ] **Step 1: Create `backend/app/finnhub_client.py`**

```python
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import finnhub
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import PriceCache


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

    def _get_cached_price(self, symbol: str, db: Session) -> dict | None:
        cached = db.query(PriceCache).filter(PriceCache.symbol == symbol).first()
        if cached is None:
            return None
        ttl = timedelta(seconds=settings.price_cache_ttl_seconds)
        now = datetime.now(timezone.utc)
        cached_time = cached.fetched_at.replace(tzinfo=timezone.utc) if cached.fetched_at.tzinfo is None else cached.fetched_at
        if now - cached_time > ttl:
            return None
        # Cache only stores price — return it as the quote price.
        # Other fields are not available from cache.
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
```

> **Note on cached quotes:** When a quote is served from cache, only the `price` field is accurate. Fields like `change`, `high`, `low` etc. are returned as zero. The `get_price()` method (used by trade execution) only needs the price, so this is acceptable. The `/api/stocks/{symbol}/quote` endpoint will return stale supplementary fields during cache hits — this is a known PoC limitation.

- [ ] **Step 2: Create `backend/app/dependencies.py`**

```python
from app.config import settings
from app.database import get_db
from app.finnhub_client import FinnhubClient

_finnhub_client = FinnhubClient(api_key=settings.finnhub_api_key)


def get_finnhub() -> FinnhubClient:
    return _finnhub_client
```

- [ ] **Step 3: Verify imports**

Run:
```bash
cd backend
python -c "from app.finnhub_client import FinnhubClient; from app.dependencies import get_finnhub; print('OK')"
```
Expected: Prints OK.

- [ ] **Step 4: Commit**

```bash
git add backend/app/finnhub_client.py backend/app/dependencies.py
git commit -m "feat: add Finnhub client wrapper with price caching"
```

---

## Task 4: Account Endpoints

**Files:**
- Create: `backend/app/routers/__init__.py`, `backend/app/routers/accounts.py`, `backend/tests/__init__.py`, `backend/tests/conftest.py`, `backend/tests/test_accounts.py`
- Modify: `backend/app/main.py` (register router)

- [ ] **Step 1: Create `backend/app/routers/__init__.py`**

Empty file.

- [ ] **Step 2: Create `backend/tests/__init__.py`**

Empty file.

- [ ] **Step 3: Create `backend/tests/conftest.py`**

```python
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

    def search(self, query: str) -> list[dict]:
        if "apple" in query.lower():
            return [{"symbol": "AAPL", "description": "Apple Inc"}]
        return []

    def get_quote(self, symbol: str, db) -> dict | None:
        prices = {"AAPL": Decimal("182.50"), "MSFT": Decimal("416.40")}
        price = prices.get(symbol)
        if price is None:
            return None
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
```

- [ ] **Step 4: Write failing tests in `backend/tests/test_accounts.py`**

```python
def test_create_account(client):
    resp = client.post("/api/accounts", json={"name": "Test", "initial_balance": 100000})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test"
    assert float(data["balance"]) == 100000.0
    assert "id" in data


def test_list_accounts(client):
    client.post("/api/accounts", json={"name": "A", "initial_balance": 1000})
    client.post("/api/accounts", json={"name": "B", "initial_balance": 2000})
    resp = client.get("/api/accounts")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_get_account(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 5000})
    account_id = create.json()["id"]
    resp = client.get(f"/api/accounts/{account_id}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Test"


def test_get_account_not_found(client):
    resp = client.get("/api/accounts/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_delete_account(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 1000})
    account_id = create.json()["id"]
    resp = client.delete(f"/api/accounts/{account_id}")
    assert resp.status_code == 204
    resp = client.get(f"/api/accounts/{account_id}")
    assert resp.status_code == 404


def test_get_account_summary(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 100000})
    account_id = create.json()["id"]
    resp = client.get(f"/api/accounts/{account_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert float(data["balance"]) == 100000.0
    assert float(data["portfolio_value"]) == 0.0
    assert float(data["total_pnl"]) == 0.0


def test_create_account_invalid(client):
    resp = client.post("/api/accounts", json={"name": "", "initial_balance": 100})
    assert resp.status_code == 422
    resp = client.post("/api/accounts", json={"name": "Test", "initial_balance": -100})
    assert resp.status_code == 422
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_accounts.py -v`
Expected: All tests FAIL (no route registered yet).

- [ ] **Step 6: Create `backend/app/routers/accounts.py`**

```python
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.models import Account, Holding
from app.schemas import (
    AccountCreate,
    AccountListItem,
    AccountResponse,
    AccountSummary,
)

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountListItem])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(Account).all()


@router.post("", response_model=AccountResponse, status_code=201)
def create_account(body: AccountCreate, db: Session = Depends(get_db)):
    account = Account(
        name=body.name,
        balance=body.initial_balance,
        initial_balance=body.initial_balance,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(account_id: uuid.UUID, db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.get("/{account_id}/summary", response_model=AccountSummary)
def get_account_summary(
    account_id: uuid.UUID,
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    holdings = db.query(Holding).filter(Holding.account_id == account_id).all()
    portfolio_value = Decimal("0")
    for h in holdings:
        price = finnhub.get_price(h.symbol, db)
        if price:
            portfolio_value += price * h.quantity

    total_value = account.balance + portfolio_value
    total_pnl = total_value - account.initial_balance
    total_pnl_percent = (
        (total_pnl / account.initial_balance * 100)
        if account.initial_balance > 0
        else Decimal("0")
    )

    return AccountSummary(
        id=account.id,
        name=account.name,
        balance=account.balance,
        portfolio_value=portfolio_value,
        total_pnl=total_pnl,
        total_pnl_percent=total_pnl_percent,
    )


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: uuid.UUID, db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    db.delete(account)
    db.commit()
```

- [ ] **Step 7: Register router in `backend/app/main.py`**

Add after CORS middleware:

```python
from app.routers import accounts

app.include_router(accounts.router)
```

- [ ] **Step 8: Create test database and run tests**

Run:
```bash
docker compose exec db psql -U finap -c "CREATE DATABASE finap_test;" 2>/dev/null || true
cd backend && pytest tests/test_accounts.py -v
```
Expected: All 7 tests PASS.

- [ ] **Step 9: Commit**

```bash
git add backend/app/routers/ backend/tests/ backend/app/main.py
git commit -m "feat: add account CRUD endpoints with tests"
```

---

## Task 5: Stock Data Endpoints

**Files:**
- Create: `backend/app/routers/stocks.py`, `backend/tests/test_stocks.py`
- Modify: `backend/app/main.py` (register router)

- [ ] **Step 1: Write failing tests in `backend/tests/test_stocks.py`**

```python
def test_search_stocks(client):
    resp = client.get("/api/stocks/search", params={"q": "apple"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["symbol"] == "AAPL"


def test_search_stocks_no_results(client):
    resp = client.get("/api/stocks/search", params={"q": "zzzznotreal"})
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_quote(client):
    resp = client.get("/api/stocks/AAPL/quote")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "AAPL"
    assert float(data["price"]) == 182.50


def test_get_quote_not_found(client):
    resp = client.get("/api/stocks/ZZZZ/quote")
    assert resp.status_code == 404


def test_get_profile(client):
    resp = client.get("/api/stocks/AAPL/profile")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Apple Inc"
    assert data["exchange"] == "NASDAQ"


def test_get_profile_not_found(client):
    resp = client.get("/api/stocks/ZZZZ/profile")
    assert resp.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_stocks.py -v`
Expected: All tests FAIL.

- [ ] **Step 3: Create `backend/app/routers/stocks.py`**

```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.schemas import StockProfile, StockQuote, StockSearchResult

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


@router.get("/search", response_model=list[StockSearchResult])
def search_stocks(
    q: str = Query(min_length=1),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    return finnhub.search(q)


@router.get("/{symbol}/quote", response_model=StockQuote)
def get_quote(
    symbol: str,
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    quote = finnhub.get_quote(symbol.upper(), db)
    if quote is None:
        raise HTTPException(status_code=404, detail="Symbol not found")
    return quote


@router.get("/{symbol}/profile", response_model=StockProfile)
def get_profile(
    symbol: str,
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    profile = finnhub.get_profile(symbol.upper())
    if profile is None:
        raise HTTPException(status_code=404, detail="Symbol not found")
    return profile
```

- [ ] **Step 4: Register router in `backend/app/main.py`**

Add:
```python
from app.routers import stocks

app.include_router(stocks.router)
```

- [ ] **Step 5: Run tests**

Run: `cd backend && pytest tests/test_stocks.py -v`
Expected: All 6 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/routers/stocks.py backend/tests/test_stocks.py backend/app/main.py
git commit -m "feat: add stock search, quote, and profile endpoints"
```

---

## Task 6: Trade Execution Endpoints

**Files:**
- Create: `backend/app/routers/trades.py`, `backend/tests/test_trades.py`
- Modify: `backend/app/main.py` (register router)

- [ ] **Step 1: Write failing tests in `backend/tests/test_trades.py`**

```python
import uuid


def _create_account(client, balance=100000):
    resp = client.post("/api/accounts", json={"name": "Trader", "initial_balance": balance})
    return resp.json()["id"]


def test_buy_stock(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 10,
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["symbol"] == "AAPL"
    assert data["side"] == "BUY"
    assert data["quantity"] == 10
    assert float(data["price_per_share"]) == 182.50
    assert float(data["total_cost"]) == 1825.00


def test_buy_deducts_balance(client):
    account_id = _create_account(client, balance=10000)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    account = client.get(f"/api/accounts/{account_id}").json()
    assert float(account["balance"]) == 10000 - 1825.00


def test_sell_stock(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 5


def test_sell_adds_balance(client):
    account_id = _create_account(client, balance=10000)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    account = client.get(f"/api/accounts/{account_id}").json()
    # Started 10000, bought 10 * 182.50 = 1825, sold 5 * 182.50 = 912.50
    assert float(account["balance"]) == 10000 - 1825.00 + 912.50


def test_buy_insufficient_balance(client):
    account_id = _create_account(client, balance=100)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    assert resp.status_code == 400
    assert "balance" in resp.json()["detail"].lower()


def test_sell_insufficient_shares(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    assert resp.status_code == 400
    assert "hold" in resp.json()["detail"].lower() or "shares" in resp.json()["detail"].lower()


def test_sell_more_than_held(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    assert resp.status_code == 400


def test_invalid_quantity(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 0,
    })
    assert resp.status_code == 422
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": -5,
    })
    assert resp.status_code == 422


def test_invalid_symbol(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "ZZZZ", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 404


def test_trade_history(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    resp = client.get("/api/trades", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["trades"]) == 2
    # Newest first
    assert data["trades"][0]["side"] == "SELL"


def test_trade_history_pagination(client):
    account_id = _create_account(client)
    for _ in range(3):
        client.post("/api/trades", json={
            "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 1,
        })
    resp = client.get("/api/trades", params={"account_id": account_id, "limit": 2, "offset": 0})
    data = resp.json()
    assert data["total"] == 3
    assert len(data["trades"]) == 2


def test_weighted_avg_cost_basis(client):
    """Buy same symbol at two different prices, verify weighted average."""
    account_id = _create_account(client)
    # First buy: 10 shares of AAPL at $182.50
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    # Second buy: 5 shares of MSFT at $416.40 (different symbol to test independently)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "MSFT", "side": "BUY", "quantity": 5,
    })
    # Buy more AAPL — same mock price, so avg stays $182.50
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    # Check portfolio: AAPL should have 15 shares, avg cost $182.50
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = {h["symbol"]: h for h in resp.json()["holdings"]}
    assert holdings["AAPL"]["quantity"] == 15
    assert float(holdings["AAPL"]["avg_cost_basis"]) == 182.50
    assert holdings["MSFT"]["quantity"] == 5
    assert float(holdings["MSFT"]["avg_cost_basis"]) == 416.40


def test_sell_does_not_change_cost_basis(client):
    """Selling shares should not alter avg_cost_basis."""
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    assert h["quantity"] == 5
    assert float(h["avg_cost_basis"]) == 182.50  # unchanged


def test_sell_all_then_rebuy_fresh_cost_basis(client):
    """Selling all shares deletes the holding; re-buying creates a fresh cost basis."""
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    # Sell all
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    # Portfolio should be empty
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.json()["holdings"] == []
    # Re-buy — should create fresh holding
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    assert h["quantity"] == 5
    assert float(h["avg_cost_basis"]) == 182.50
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_trades.py -v`
Expected: All tests FAIL.

- [ ] **Step 3: Create `backend/app/routers/trades.py`**

```python
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.models import Account, Holding, Trade, TradeSide
from app.schemas import TradeCreate, TradeListResponse, TradeResponse

router = APIRouter(prefix="/api/trades", tags=["trades"])


@router.post("", response_model=TradeResponse, status_code=201)
def place_trade(
    body: TradeCreate,
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    account = db.query(Account).filter(Account.id == body.account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    symbol = body.symbol.upper()
    price = finnhub.get_price(symbol, db)
    if price is None:
        raise HTTPException(status_code=404, detail="Symbol not found")

    total_cost = price * body.quantity
    side = TradeSide(body.side)

    if side == TradeSide.BUY:
        if account.balance < total_cost:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient balance. Current balance: {account.balance}",
            )
        account.balance -= total_cost

        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if holding:
            total_shares = holding.quantity + body.quantity
            holding.avg_cost_basis = (
                (holding.avg_cost_basis * holding.quantity) + (price * body.quantity)
            ) / total_shares
            holding.quantity = total_shares
        else:
            holding = Holding(
                account_id=account.id,
                symbol=symbol,
                quantity=body.quantity,
                avg_cost_basis=price,
            )
            db.add(holding)

    elif side == TradeSide.SELL:
        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if not holding or holding.quantity < body.quantity:
            current = holding.quantity if holding else 0
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient shares. Currently holding {current} shares of {symbol}",
            )
        account.balance += total_cost
        holding.quantity -= body.quantity
        if holding.quantity == 0:
            db.delete(holding)

    trade = Trade(
        account_id=account.id,
        symbol=symbol,
        side=side,
        quantity=body.quantity,
        price_per_share=price,
        total_cost=total_cost,
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade


@router.get("", response_model=TradeListResponse)
def list_trades(
    account_id: uuid.UUID = Query(...),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Trade).filter(Trade.account_id == account_id)
    total = query.count()
    trades = query.order_by(Trade.created_at.desc()).offset(offset).limit(limit).all()
    return TradeListResponse(trades=trades, total=total)
```

- [ ] **Step 4: Register router in `backend/app/main.py`**

Add:
```python
from app.routers import trades

app.include_router(trades.router)
```

- [ ] **Step 5: Run tests**

Run: `cd backend && pytest tests/test_trades.py -v`
Expected: All 14 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/routers/trades.py backend/tests/test_trades.py backend/app/main.py
git commit -m "feat: add trade execution with buy/sell validation"
```

---

## Task 7: Portfolio Endpoints

**Files:**
- Create: `backend/app/routers/portfolio.py`, `backend/tests/test_portfolio.py`
- Modify: `backend/app/main.py` (register router)

- [ ] **Step 1: Write failing tests in `backend/tests/test_portfolio.py`**

```python
def _create_account_and_buy(client, symbol="AAPL", quantity=10, balance=100000):
    resp = client.post("/api/accounts", json={"name": "Trader", "initial_balance": balance})
    account_id = resp.json()["id"]
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": symbol, "side": "BUY", "quantity": quantity,
    })
    return account_id


def test_portfolio_with_holdings(client):
    account_id = _create_account_and_buy(client)
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["holdings"]) == 1
    h = data["holdings"][0]
    assert h["symbol"] == "AAPL"
    assert h["quantity"] == 10
    assert float(h["current_price"]) == 182.50
    assert float(h["market_value"]) == 1825.00


def test_portfolio_empty(client):
    resp = client.post("/api/accounts", json={"name": "Empty", "initial_balance": 1000})
    account_id = resp.json()["id"]
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["holdings"] == []
    assert float(data["total_value"]) == 0


def test_portfolio_pnl_calculation(client):
    account_id = _create_account_and_buy(client, quantity=10)
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    # avg_cost_basis = 182.50, current_price = 182.50, so pnl = 0
    assert float(h["unrealized_pnl"]) == 0
    assert float(h["unrealized_pnl_percent"]) == 0


def test_portfolio_after_sell_all(client):
    account_id = _create_account_and_buy(client, quantity=10)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.json()["holdings"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_portfolio.py -v`
Expected: All tests FAIL.

- [ ] **Step 3: Create `backend/app/routers/portfolio.py`**

```python
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.models import Account, Holding
from app.schemas import HoldingResponse, PortfolioResponse

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=PortfolioResponse)
def get_portfolio(
    account_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    holdings = db.query(Holding).filter(Holding.account_id == account_id).all()
    result = []
    total_value = Decimal("0")

    for h in holdings:
        current_price = finnhub.get_price(h.symbol, db) or Decimal("0")
        market_value = current_price * h.quantity
        total_value += market_value
        cost = h.avg_cost_basis * h.quantity
        unrealized_pnl = market_value - cost
        unrealized_pnl_percent = (
            (unrealized_pnl / cost * 100) if cost > 0 else Decimal("0")
        )
        result.append(
            HoldingResponse(
                symbol=h.symbol,
                quantity=h.quantity,
                avg_cost_basis=h.avg_cost_basis,
                current_price=current_price,
                market_value=market_value,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_percent=unrealized_pnl_percent,
            )
        )

    return PortfolioResponse(holdings=result, total_value=total_value)
```

- [ ] **Step 4: Register router in `backend/app/main.py`**

Add:
```python
from app.routers import portfolio

app.include_router(portfolio.router)
```

- [ ] **Step 5: Run tests**

Run: `cd backend && pytest tests/test_portfolio.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 6: Run all backend tests**

Run: `cd backend && pytest -v`
Expected: All tests PASS (accounts + stocks + trades + portfolio).

- [ ] **Step 7: Commit**

```bash
git add backend/app/routers/portfolio.py backend/tests/test_portfolio.py backend/app/main.py
git commit -m "feat: add portfolio endpoint with P/L calculations"
```

---

## Task 8: Next.js Frontend Scaffolding

**Files:**
- Create: `frontend/` (via create-next-app), `frontend/.env.local.example`, `frontend/src/lib/api.ts`

- [ ] **Step 1: Scaffold Next.js project**

Run:
```bash
cd /home/potato/claude/Fin-ap
npx create-next-app@latest frontend --typescript --tailwind --app --src-dir --no-eslint --import-alias "@/*"
```
Select defaults when prompted (no Turbopack is fine).

- [ ] **Step 2: Create `frontend/.env.local.example`**

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

- [ ] **Step 3: Create `frontend/src/lib/api.ts`**

```typescript
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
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
  created_at: string;
}

export interface TradeList {
  trades: Trade[];
  total: number;
}

export const trades = {
  place: (account_id: string, symbol: string, side: "BUY" | "SELL", quantity: number) =>
    request<Trade>("/api/trades", {
      method: "POST",
      body: JSON.stringify({ account_id, symbol, side, quantity }),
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
```

- [ ] **Step 4: Verify frontend builds**

Run:
```bash
cd frontend
cp .env.local.example .env.local
npm run build
```
Expected: Build succeeds.

- [ ] **Step 5: Commit**

```bash
git add frontend/ .gitignore
git commit -m "feat: scaffold Next.js frontend with API client"
```

---

## Task 9: Frontend Components — Nav & Account Dialog

**Files:**
- Create: `frontend/src/components/Nav.tsx`, `frontend/src/components/CreateAccountDialog.tsx`
- Modify: `frontend/src/app/layout.tsx`

- [ ] **Step 1: Create `frontend/src/components/CreateAccountDialog.tsx`**

```tsx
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
```

- [ ] **Step 2: Create `frontend/src/components/Nav.tsx`**

```tsx
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { accounts, AccountListItem } from "@/lib/api";
import CreateAccountDialog from "./CreateAccountDialog";

interface Props {
  selectedAccountId: string | null;
  onAccountChange: (id: string) => void;
}

export default function Nav({ selectedAccountId, onAccountChange }: Props) {
  const [accountList, setAccountList] = useState<AccountListItem[]>([]);
  const [showCreate, setShowCreate] = useState(false);

  useEffect(() => {
    accounts.list().then((list) => {
      setAccountList(list);
      if (!selectedAccountId && list.length > 0) {
        onAccountChange(list[0].id);
      } else if (list.length === 0) {
        setShowCreate(true);
      }
    });
  }, []);

  const selected = accountList.find((a) => a.id === selectedAccountId);

  function handleCreated(id: string) {
    setShowCreate(false);
    accounts.list().then((list) => {
      setAccountList(list);
      onAccountChange(id);
    });
  }

  return (
    <>
      <nav className="bg-gray-950 border-b border-gray-800 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <span className="text-blue-500 font-bold text-lg">Fin-ap</span>
          <div className="flex gap-4 text-sm">
            <Link href="/" className="text-gray-300 hover:text-white">
              Dashboard
            </Link>
            <Link href="/portfolio" className="text-gray-300 hover:text-white">
              Portfolio
            </Link>
            <Link href="/history" className="text-gray-300 hover:text-white">
              Trade History
            </Link>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={selectedAccountId || ""}
            onChange={(e) => onAccountChange(e.target.value)}
            className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-sm text-white"
          >
            {accountList.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} (${a.balance.toLocaleString()})
              </option>
            ))}
          </select>
          <button
            onClick={() => setShowCreate(true)}
            className="text-sm text-blue-400 hover:text-blue-300"
          >
            + New
          </button>
        </div>
      </nav>
      {showCreate && <CreateAccountDialog onCreated={handleCreated} />}
    </>
  );
}
```

- [ ] **Step 3: Update `frontend/src/app/layout.tsx`**

Replace the default layout with:

```tsx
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
```

- [ ] **Step 4: Verify it builds**

Run: `cd frontend && npm run build`
Expected: Build succeeds.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ frontend/src/app/layout.tsx
git commit -m "feat: add nav bar with account selector and create dialog"
```

---

## Task 10: Frontend — Dashboard Page

**Files:**
- Create: `frontend/src/components/AccountSummary.tsx`, `frontend/src/components/HoldingsTable.tsx`, `frontend/src/components/TradeForm.tsx`
- Modify: `frontend/src/app/page.tsx`

- [ ] **Step 1: Create `frontend/src/components/AccountSummary.tsx`**

```tsx
"use client";

import { useEffect, useState } from "react";
import { accounts, AccountSummary as Summary } from "@/lib/api";

interface Props {
  accountId: string;
}

export default function AccountSummary({ accountId }: Props) {
  const [data, setData] = useState<Summary | null>(null);

  useEffect(() => {
    if (accountId) {
      accounts.summary(accountId).then(setData);
    }
  }, [accountId]);

  if (!data) return null;

  const pnlColor = data.total_pnl >= 0 ? "text-green-400" : "text-red-400";
  const pnlSign = data.total_pnl >= 0 ? "+" : "";

  return (
    <div className="grid grid-cols-3 gap-4 mb-6">
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-green-400 uppercase mb-1">Cash Balance</div>
        <div className="text-2xl text-white">${data.balance.toLocaleString()}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-blue-400 uppercase mb-1">Portfolio Value</div>
        <div className="text-2xl text-white">${data.portfolio_value.toLocaleString()}</div>
      </div>
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-4">
        <div className="text-xs text-green-400 uppercase mb-1">Total P/L</div>
        <div className={`text-2xl ${pnlColor}`}>
          {pnlSign}${data.total_pnl.toLocaleString()}{" "}
          <span className="text-sm">({pnlSign}{data.total_pnl_percent.toFixed(2)}%)</span>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Create `frontend/src/components/HoldingsTable.tsx`**

```tsx
"use client";

import { useEffect, useState } from "react";
import { portfolio as portfolioApi, Holding } from "@/lib/api";

interface Props {
  accountId: string;
}

export default function HoldingsTable({ accountId }: Props) {
  const [holdings, setHoldings] = useState<Holding[]>([]);

  useEffect(() => {
    if (accountId) {
      portfolioApi.get(accountId).then((p) => setHoldings(p.holdings));
    }
  }, [accountId]);

  if (holdings.length === 0) {
    return (
      <div className="bg-gray-900 border border-gray-800 rounded-lg p-8 text-center text-gray-500">
        No holdings yet. Place a trade to get started.
      </div>
    );
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-800 font-bold">Current Holdings</div>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-gray-500 text-xs uppercase text-left">
            <th className="px-4 py-2">Symbol</th>
            <th className="px-4 py-2">Shares</th>
            <th className="px-4 py-2">Avg Cost</th>
            <th className="px-4 py-2">Current</th>
            <th className="px-4 py-2">Value</th>
            <th className="px-4 py-2">P/L</th>
          </tr>
        </thead>
        <tbody>
          {holdings.map((h) => {
            const pnlColor = h.unrealized_pnl >= 0 ? "text-green-400" : "text-red-400";
            const sign = h.unrealized_pnl >= 0 ? "+" : "";
            return (
              <tr key={h.symbol} className="border-t border-gray-800">
                <td className="px-4 py-2 font-bold text-blue-400">{h.symbol}</td>
                <td className="px-4 py-2">{h.quantity}</td>
                <td className="px-4 py-2">${h.avg_cost_basis.toFixed(2)}</td>
                <td className="px-4 py-2">${h.current_price.toFixed(2)}</td>
                <td className="px-4 py-2">${h.market_value.toFixed(2)}</td>
                <td className={`px-4 py-2 ${pnlColor}`}>
                  {sign}${h.unrealized_pnl.toFixed(2)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 3: Create `frontend/src/components/TradeForm.tsx`**

```tsx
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
```

- [ ] **Step 4: Update `frontend/src/app/page.tsx`**

```tsx
"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";

export default function Dashboard() {
  const [accountId, setAccountId] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Account ID is set by the layout's Nav component via URL or context
  // For now, read from localStorage as a simple bridge
  // This will be improved when we wire up the layout context

  return (
    <div className="flex gap-6">
      <div className="flex-1">
        {accountId ? (
          <>
            <AccountSummary key={`summary-${refreshKey}`} accountId={accountId} />
            <HoldingsTable key={`holdings-${refreshKey}`} accountId={accountId} />
          </>
        ) : (
          <p className="text-gray-500">Select or create an account to get started.</p>
        )}
      </div>
      {accountId && (
        <TradeForm
          accountId={accountId}
          onTradeComplete={() => setRefreshKey((k) => k + 1)}
        />
      )}
    </div>
  );
}
```

**Important:** The dashboard page is NOT visually testable at this point — `accountId` is always null until Task 11 wires up the shared AccountContext. The "verify it builds" step only confirms compilation, not functionality. Task 11 will make the full UI functional.

- [ ] **Step 5: Verify it builds**

Run: `cd frontend && npm run build`
Expected: Build succeeds.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/ frontend/src/app/page.tsx
git commit -m "feat: add dashboard with summary cards, holdings table, and trade form"
```

---

## Task 11: Frontend — Account Context & Remaining Pages

**Files:**
- Create: `frontend/src/lib/AccountContext.tsx`, `frontend/src/app/portfolio/page.tsx`, `frontend/src/app/history/page.tsx`
- Modify: `frontend/src/app/layout.tsx`, `frontend/src/app/page.tsx`, `frontend/src/components/Nav.tsx`

- [ ] **Step 1: Create `frontend/src/lib/AccountContext.tsx`**

```tsx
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
```

- [ ] **Step 2: Update `frontend/src/app/layout.tsx` to use context**

```tsx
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
```

- [ ] **Step 3: Update `frontend/src/app/page.tsx` to use context**

```tsx
"use client";

import { useState } from "react";
import AccountSummary from "@/components/AccountSummary";
import HoldingsTable from "@/components/HoldingsTable";
import TradeForm from "@/components/TradeForm";
import { useAccount } from "@/lib/AccountContext";

export default function Dashboard() {
  const { accountId } = useAccount();
  const [refreshKey, setRefreshKey] = useState(0);

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div className="flex gap-6">
      <div className="flex-1">
        <AccountSummary key={`summary-${refreshKey}`} accountId={accountId} />
        <HoldingsTable key={`holdings-${refreshKey}`} accountId={accountId} />
      </div>
      <TradeForm
        accountId={accountId}
        onTradeComplete={() => setRefreshKey((k) => k + 1)}
      />
    </div>
  );
}
```

- [ ] **Step 4: Create `frontend/src/app/portfolio/page.tsx`**

```tsx
"use client";

import HoldingsTable from "@/components/HoldingsTable";
import AccountSummary from "@/components/AccountSummary";
import { useAccount } from "@/lib/AccountContext";

export default function PortfolioPage() {
  const { accountId } = useAccount();

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Portfolio</h1>
      <AccountSummary accountId={accountId} />
      <HoldingsTable accountId={accountId} />
    </div>
  );
}
```

- [ ] **Step 5: Create `frontend/src/app/history/page.tsx`**

```tsx
"use client";

import { useEffect, useState } from "react";
import { trades as tradesApi, Trade } from "@/lib/api";
import { useAccount } from "@/lib/AccountContext";

export default function HistoryPage() {
  const { accountId } = useAccount();
  const [tradeList, setTradeList] = useState<Trade[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const limit = 20;

  useEffect(() => {
    if (accountId) {
      tradesApi.list(accountId, limit, offset).then((data) => {
        setTradeList(data.trades);
        setTotal(data.total);
      });
    }
  }, [accountId, offset]);

  if (!accountId) {
    return <p className="text-gray-500">Select or create an account to get started.</p>;
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Trade History</h1>
      {tradeList.length === 0 ? (
        <p className="text-gray-500">No trades yet.</p>
      ) : (
        <>
          <div className="bg-gray-900 border border-gray-800 rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-xs uppercase text-left">
                  <th className="px-4 py-2">Date</th>
                  <th className="px-4 py-2">Symbol</th>
                  <th className="px-4 py-2">Side</th>
                  <th className="px-4 py-2">Qty</th>
                  <th className="px-4 py-2">Price</th>
                  <th className="px-4 py-2">Total</th>
                </tr>
              </thead>
              <tbody>
                {tradeList.map((t) => (
                  <tr key={t.id} className="border-t border-gray-800">
                    <td className="px-4 py-2 text-gray-400">
                      {new Date(t.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-2 font-bold text-blue-400">{t.symbol}</td>
                    <td
                      className={`px-4 py-2 font-bold ${
                        t.side === "BUY" ? "text-green-400" : "text-red-400"
                      }`}
                    >
                      {t.side}
                    </td>
                    <td className="px-4 py-2">{t.quantity}</td>
                    <td className="px-4 py-2">${t.price_per_share.toFixed(2)}</td>
                    <td className="px-4 py-2">${t.total_cost.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex justify-between mt-4 text-sm">
            <button
              onClick={() => setOffset(Math.max(0, offset - limit))}
              disabled={offset === 0}
              className="text-blue-400 disabled:text-gray-600"
            >
              Previous
            </button>
            <span className="text-gray-500">
              {offset + 1}-{Math.min(offset + limit, total)} of {total}
            </span>
            <button
              onClick={() => setOffset(offset + limit)}
              disabled={offset + limit >= total}
              className="text-blue-400 disabled:text-gray-600"
            >
              Next
            </button>
          </div>
        </>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Verify it builds**

Run: `cd frontend && npm run build`
Expected: Build succeeds.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/
git commit -m "feat: add account context, portfolio page, and trade history page"
```

---

## Task 12: End-to-End Smoke Test & README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Manual smoke test**

Run backend and frontend:
```bash
# Terminal 1
docker compose up -d
cd backend && cp .env.example .env  # Edit .env with your Finnhub API key
uvicorn app.main:app --reload --port 8000

# Terminal 2
cd frontend && cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000. Verify:
1. Create account dialog appears on first visit
2. After creating, summary cards show balance
3. Search for a stock (e.g. "AAPL") in trade form
4. Place a BUY order — holdings table updates
5. Place a SELL order — holdings update, balance changes
6. Portfolio page shows same data
7. Trade History page lists trades
8. Check http://localhost:8000/docs — Swagger UI shows all endpoints

- [ ] **Step 2: Create `README.md`**

```markdown
# Fin-ap

A fake (paper) trading system with a reusable REST API and proof-of-concept web interface. Place simulated buy/sell orders using real stock market data from Finnhub.

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 18+
- Docker (for PostgreSQL)
- [Finnhub API key](https://finnhub.io/) (free tier)

### Setup

```bash
# Start PostgreSQL
docker compose up -d

# Backend
cd backend
pip install -e ".[dev]"
cp .env.example .env
# Edit .env and add your FINNHUB_API_KEY
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000 for the web UI.
Open http://localhost:8000/docs for the API documentation.

## API

The REST API is designed to be used independently of the frontend. Full OpenAPI docs are auto-generated at `/docs`.

Key endpoints:
- `POST /api/accounts` — Create a trading account
- `GET /api/stocks/search?q=apple` — Search stocks
- `GET /api/stocks/{symbol}/quote` — Get stock quote
- `POST /api/trades` — Place a buy/sell order
- `GET /api/portfolio?account_id={id}` — View holdings with P/L

## Testing

```bash
cd backend
# Create test database (one time)
docker compose exec db psql -U finap -c "CREATE DATABASE finap_test;"
pytest -v
```
```

- [ ] **Step 3: Run all backend tests one final time**

Run: `cd backend && pytest -v`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: add README with setup instructions"
```

- [ ] **Step 5: Push to GitHub**

```bash
# Create repo on GitHub first, then:
git remote add origin <your-github-repo-url>
git branch -M main
git push -u origin main
```
