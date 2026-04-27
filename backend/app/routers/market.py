from fastapi import APIRouter

from app.market_status import get_market_status

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/status")
def market_status():
    return get_market_status()
