import logging
import requests

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Raised when an API call fails."""
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ApiClient:
    def __init__(self, base_url: str, account_id: str, timeout: int = 10):
        self._base_url = base_url.rstrip("/")
        self._account_id = account_id
        self._timeout = timeout

    def get_account_summary(self) -> dict:
        resp = requests.get(
            f"{self._base_url}/accounts/{self._account_id}/summary",
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get account summary: {resp.text}", resp.status_code)
        return resp.json()

    def get_portfolio(self) -> dict:
        resp = requests.get(
            f"{self._base_url}/portfolio",
            params={"account_id": self._account_id},
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get portfolio: {resp.text}", resp.status_code)
        return resp.json()

    def get_quote(self, symbol: str) -> dict | None:
        resp = requests.get(
            f"{self._base_url}/stocks/{symbol}/quote",
            timeout=self._timeout,
        )
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            raise ApiError(f"Failed to get quote for {symbol}: {resp.text}", resp.status_code)
        return resp.json()

    def get_recent_trades(self, limit: int = 10) -> list[dict]:
        resp = requests.get(
            f"{self._base_url}/trades",
            params={"account_id": self._account_id, "limit": limit},
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get trades: {resp.text}", resp.status_code)
        return resp.json()["trades"]

    def get_profile(self, symbol: str) -> dict | None:
        resp = requests.get(
            f"{self._base_url}/stocks/{symbol}/profile",
            timeout=self._timeout,
        )
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            raise ApiError(f"Failed to get profile for {symbol}: {resp.text}", resp.status_code)
        return resp.json()

    def place_trade(self, side: str, symbol: str, *,
                    quantity: float | None = None, amount: float | None = None) -> dict:
        body = {
            "account_id": self._account_id,
            "symbol": symbol,
            "side": side,
        }
        if quantity is not None:
            body["quantity"] = quantity
        if amount is not None:
            body["amount"] = amount

        resp = requests.post(
            f"{self._base_url}/trades",
            json=body,
            timeout=self._timeout,
        )
        if resp.status_code not in (200, 201):
            detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            raise ApiError(f"Trade failed: {detail}", resp.status_code)
        return resp.json()

    def get_market_status(self) -> dict:
        resp = requests.get(
            f"{self._base_url}/market/status",
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise ApiError(f"Failed to get market status: {resp.text}", resp.status_code)
        return resp.json()
