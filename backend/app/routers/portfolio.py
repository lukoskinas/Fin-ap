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
