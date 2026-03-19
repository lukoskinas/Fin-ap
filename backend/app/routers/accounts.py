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
