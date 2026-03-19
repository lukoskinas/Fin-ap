import uuid


def _create_account_and_buy(client, symbol="AAPL", quantity=10, balance=100000):
    resp = client.post("/api/accounts", json={"name": "Trader", "initial_balance": balance})
    account_id = resp.json()["id"]
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": symbol, "side": "BUY", "quantity": quantity,
    })
    return account_id


def test_portfolio_with_holdings(client):
    account_id = _create_account_and_buy(client)
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["holdings"]) == 1
    h = data["holdings"][0]
    assert h["symbol"] == "AAPL"
    assert h["quantity"] == 10
    assert float(h["current_price"]) == 182.50
    assert float(h["market_value"]) == 1825.00


def test_portfolio_empty(client):
    resp = client.post("/api/accounts", json={"name": "Empty", "initial_balance": 1000})
    account_id = resp.json()["id"]
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["holdings"] == []
    assert float(data["total_value"]) == 0


def test_portfolio_pnl_calculation(client):
    account_id = _create_account_and_buy(client, quantity=10)
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    h = resp.json()["holdings"][0]
    # avg_cost_basis = 182.50, current_price = 182.50, so pnl = 0
    assert float(h["unrealized_pnl"]) == 0
    assert float(h["unrealized_pnl_percent"]) == 0


def test_portfolio_after_sell_all(client):
    account_id = _create_account_and_buy(client, quantity=10)
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 10,
    })
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    assert resp.json()["holdings"] == []


def test_portfolio_account_not_found(client):
    resp = client.get("/api/portfolio", params={"account_id": str(uuid.uuid4())})
    assert resp.status_code == 404
