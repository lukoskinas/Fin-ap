import uuid
from decimal import Decimal, ROUND_DOWN

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.models import Account, Holding, Trade, TradeSide
from app.schemas import TradeCreate, TradeListResponse, TradeResponse

router = APIRouter(prefix="/api/trades", tags=["trades"])


def truncate_decimal(value: Decimal, places: int = 2) -> Decimal:
    quantize_str = Decimal(10) ** -places
    return value.quantize(quantize_str, rounding=ROUND_DOWN)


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

    # Resolve quantity from dollar amount if needed
    if body.amount is not None:
        quantity = truncate_decimal(body.amount / price)
        if quantity < Decimal("0.01"):
            raise HTTPException(
                status_code=400,
                detail="Amount too small to buy minimum 0.01 shares",
            )
    else:
        quantity = body.quantity

    total_cost = price * quantity
    side = TradeSide(body.side)

    if side == TradeSide.BUY:
        if account.balance < total_cost:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient balance. Current balance: {account.balance}",
            )

        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if holding:
            total_shares = holding.quantity + quantity
            holding.avg_cost_basis = (
                (holding.avg_cost_basis * holding.quantity) + (price * quantity)
            ) / total_shares
            holding.quantity = total_shares
            account.balance -= total_cost
        else:
            position_count = (
                db.query(Holding)
                .filter(Holding.account_id == account.id)
                .count()
            )
            if position_count >= settings.max_positions:
                raise HTTPException(
                    status_code=400,
                    detail=f"Position limit reached. Maximum {settings.max_positions} positions allowed. Sell existing holdings to open new ones.",
                )
            holding = Holding(
                account_id=account.id,
                symbol=symbol,
                quantity=quantity,
                avg_cost_basis=price,
            )
            db.add(holding)
            account.balance -= total_cost

    elif side == TradeSide.SELL:
        holding = (
            db.query(Holding)
            .filter(Holding.account_id == account.id, Holding.symbol == symbol)
            .first()
        )
        if not holding or holding.quantity < quantity:
            current = holding.quantity if holding else 0
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient shares. Currently holding {current} shares of {symbol}",
            )
        account.balance += total_cost
        holding.quantity -= quantity
        if holding.quantity == 0:
            db.delete(holding)

    trade = Trade(
        account_id=account.id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price_per_share=price,
        total_cost=total_cost,
        amount=body.amount,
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
