from app.config import settings
from app.database import get_db
from app.finnhub_client import FinnhubClient

_finnhub_client = FinnhubClient(api_key=settings.finnhub_api_key)


def get_finnhub() -> FinnhubClient:
    return _finnhub_client
