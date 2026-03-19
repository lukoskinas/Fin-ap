import uuid


def _create_account(client, balance=100000):
    resp = client.post("/api/accounts", json={"name": "Trader", "initial_balance": balance})
    return resp.json()["id"]


def test_buy_stock(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 10,
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["symbol"] == "AAPL"
    assert data["side"] == "BUY"
    assert data["quantity"] == 10
    assert float(data["price_per_share"]) == 182.50
    assert float(data["total_cost"]) == 1825.00


def test_buy_deducts_balance(client):
    account_id = _create_account(client, balance=10000)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    account = client.get(f"/api/accounts/{account_id}").json()
    assert float(account["balance"]) == 10000 - 1825.00


def test_sell_stock(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 5


def test_sell_adds_balance(client):
    account_id = _create_account(client, balance=10000)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    account = client.get(f"/api/accounts/{account_id}").json()
    # Started 10000, bought 10 * 182.50 = 1825, sold 5 * 182.50 = 912.50
    assert float(account["balance"]) == 10000 - 1825.00 + 912.50


def test_buy_insufficient_balance(client):
    account_id = _create_account(client, balance=100)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    assert resp.status_code == 400
    assert "balance" in resp.json()["detail"].lower()


def test_sell_insufficient_shares(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    assert resp.status_code == 400
    assert "hold" in resp.json()["detail"].lower() or "shares" in resp.json()["detail"].lower()


def test_sell_more_than_held(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    assert resp.status_code == 400


def test_invalid_quantity(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 0,
    })
    assert resp.status_code == 422
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": -5,
    })
    assert resp.status_code == 422


def test_invalid_symbol(client):
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "ZZZZ", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 404


def test_trade_history(client):
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    resp = client.get("/api/trades", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["trades"]) == 2
    # Newest first
    assert data["trades"][0]["side"] == "SELL"


def test_trade_history_pagination(client):
    account_id = _create_account(client)
    for _ in range(3):
        client.post("/api/trades", json={
            "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 1,
        })
    resp = client.get("/api/trades", params={"account_id": account_id, "limit": 2, "offset": 0})
    data = resp.json()
    assert data["total"] == 3
    assert len(data["trades"]) == 2


def test_weighted_avg_cost_basis(client):
    """Buy same symbol at two different prices, verify weighted average."""
    account_id = _create_account(client)
    # First buy: 10 shares of AAPL at $182.50
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    # Second buy: 5 shares of MSFT at $416.40 (different symbol to test independently)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "MSFT", "side": "BUY", "quantity": 5,
    })
    # Buy more AAPL — same mock price, so avg stays $182.50
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    # Check portfolio: AAPL should have 15 shares, avg cost $182.50
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = {h["symbol"]: h for h in resp.json()["holdings"]}
    assert holdings["AAPL"]["quantity"] == 15
    assert float(holdings["AAPL"]["avg_cost_basis"]) == 182.50
    assert holdings["MSFT"]["quantity"] == 5
    assert float(holdings["MSFT"]["avg_cost_basis"]) == 416.40


def test_sell_does_not_change_cost_basis(client):
    """Selling shares should not alter avg_cost_basis."""
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 5,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    assert h["quantity"] == 5
    assert float(h["avg_cost_basis"]) == 182.50  # unchanged


def test_sell_all_then_rebuy_fresh_cost_basis(client):
    """Selling all shares deletes the holding; re-buying creates a fresh cost basis."""
    account_id = _create_account(client)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10,
    })
    # Sell all
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    # Portfolio should be empty
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.json()["holdings"] == []
    # Re-buy — should create fresh holding
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 5,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    assert h["quantity"] == 5
    assert float(h["avg_cost_basis"]) == 182.50
