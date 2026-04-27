from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    yield TestClient(app)


class TestMarketStatusEndpoint:
    def test_returns_open_status(self, client):
        mock_status = {
            "is_open": True,
            "status": "OPEN",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-28T16:00:00-04:00",
        }
        with patch("app.routers.market.get_market_status", return_value=mock_status):
            resp = client.get("/api/market/status")

        assert resp.status_code == 200
        data = resp.json()
        assert data["is_open"] is True
        assert data["status"] == "OPEN"
        assert "next_close" in data
        assert "next_open" in data

    def test_returns_closed_status(self, client):
        mock_status = {
            "is_open": False,
            "status": "CLOSED",
            "next_open": "2026-04-29T09:30:00-04:00",
            "next_close": "2026-04-29T16:00:00-04:00",
        }
        with patch("app.routers.market.get_market_status", return_value=mock_status):
            resp = client.get("/api/market/status")

        assert resp.status_code == 200
        assert resp.json()["is_open"] is False
        assert resp.json()["status"] == "CLOSED"
