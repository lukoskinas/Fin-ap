import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_finnhub
from app.finnhub_client import FinnhubClient
from app.models import Account, Holding
from app.schemas import NewsResponse

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("/company/{symbol}", response_model=NewsResponse)
def get_company_news(
    symbol: str,
    from_date: str = Query(default=None),
    to_date: str = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    today = date.today()
    if to_date is None:
        to_date = today.isoformat()
    if from_date is None:
        from_date = (today - timedelta(days=7)).isoformat()

    articles = finnhub.get_company_news(symbol.upper(), from_date, to_date)
    for article in articles:
        article["category"] = "company"
    return {"articles": articles[:limit]}


@router.get("/market", response_model=NewsResponse)
def get_market_news(
    limit: int = Query(default=20, ge=1, le=100),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    articles = finnhub.get_market_news("general")
    for article in articles:
        article["category"] = "market"
    return {"articles": articles[:limit]}


@router.get("/portfolio/{account_id}", response_model=NewsResponse)
def get_portfolio_news(
    account_id: uuid.UUID,
    from_date: str = Query(default=None),
    to_date: str = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    finnhub: FinnhubClient = Depends(get_finnhub),
):
    account = db.query(Account).filter(Account.id == account_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")

    today = date.today()
    if to_date is None:
        to_date = today.isoformat()
    if from_date is None:
        from_date = (today - timedelta(days=7)).isoformat()

    holdings = (
        db.query(Holding)
        .filter(Holding.account_id == account_id)
        .order_by(Holding.quantity.desc())
        .limit(10)
        .all()
    )

    if not holdings:
        articles = finnhub.get_market_news("general")
        for article in articles:
            article["category"] = "market"
        return {"articles": articles[:limit]}

    tickers = [h.symbol for h in holdings]

    all_articles = []
    for ticker in tickers:
        try:
            ticker_articles = finnhub.get_company_news(ticker, from_date, to_date)
            for article in ticker_articles[:10]:
                article["category"] = "company"
                all_articles.append(article)
        except HTTPException:
            continue

    seen_urls = set()
    unique_articles = []
    for a in all_articles:
        if a.get("url") not in seen_urls:
            seen_urls.add(a.get("url"))
            unique_articles.append(a)
    all_articles = unique_articles

    all_articles.sort(key=lambda a: a.get("datetime", 0), reverse=True)

    if not all_articles:
        fallback = finnhub.get_market_news("general")
        for article in fallback:
            article["category"] = "market"
        return {"articles": fallback[:limit]}

    return {"articles": all_articles[:limit]}
