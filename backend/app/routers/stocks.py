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
