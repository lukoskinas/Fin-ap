import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


# --- Account ---


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    initial_balance: Decimal = Field(gt=0)


class AccountResponse(BaseModel):
    id: uuid.UUID
    name: str
    balance: float
    initial_balance: float
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AccountListItem(BaseModel):
    id: uuid.UUID
    name: str
    balance: float
    created_at: datetime

    model_config = {"from_attributes": True}


class AccountSummary(BaseModel):
    id: uuid.UUID
    name: str
    balance: float
    portfolio_value: float
    total_pnl: float
    total_pnl_percent: float


# --- Trade ---


class TradeCreate(BaseModel):
    account_id: uuid.UUID
    symbol: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    quantity: Decimal | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def exactly_one_of_quantity_or_amount(self):
        if self.quantity is not None and self.amount is not None:
            raise ValueError("Provide exactly one of quantity or amount, not both")
        if self.quantity is None and self.amount is None:
            raise ValueError("Provide exactly one of quantity or amount")
        return self


class TradeResponse(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    symbol: str
    side: str
    quantity: float
    price_per_share: float
    total_cost: float
    amount: float | None = None
    created_at: datetime

    model_config = {"from_attributes": True, "use_enum_values": True}


class TradeListResponse(BaseModel):
    trades: list[TradeResponse]
    total: int


# --- Portfolio ---


class HoldingResponse(BaseModel):
    symbol: str
    quantity: float
    avg_cost_basis: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_percent: float


class PortfolioResponse(BaseModel):
    holdings: list[HoldingResponse]
    total_value: float


# --- Stock ---


class StockSearchResult(BaseModel):
    symbol: str
    description: str


class StockQuote(BaseModel):
    symbol: str
    price: float
    change: float
    percent_change: float
    high: float
    low: float
    open: float
    previous_close: float
    timestamp: int


class StockProfile(BaseModel):
    symbol: str
    name: str
    sector: str
    logo: str
    currency: str
    exchange: str


# --- News ---


class NewsArticle(BaseModel):
    headline: str
    summary: str
    source: str
    url: str
    image: str | None = None
    datetime: int
    related: str
    category: Literal["company", "market"]


class NewsResponse(BaseModel):
    articles: list[NewsArticle]
