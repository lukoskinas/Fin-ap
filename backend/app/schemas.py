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
