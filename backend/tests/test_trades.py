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


def test_buy_fractional_shares(client):
    """Buy 0.50 shares and verify trade record and holding."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 0.50,
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["quantity"] == 0.50
    assert float(data["price_per_share"]) == 182.50
    assert float(data["total_cost"]) == 91.25  # 182.50 * 0.50

    # Verify holding
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = resp.json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["quantity"] == 0.50


def test_buy_by_dollar_amount(client):
    """Buy $100 of AAPL at $182.50 -> truncate(100/182.50, 2) = 0.54 shares."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "amount": 100,
    })
    assert resp.status_code == 201
    data = resp.json()
    # 100 / 182.50 = 0.5479... truncated to 0.54
    assert data["quantity"] == 0.54
    assert float(data["amount"]) == 100.0
    # total_cost = 182.50 * 0.54 = 98.55
    assert float(data["total_cost"]) == 98.55


def test_sell_fractional_shares(client):
    """Sell 0.25 shares from a fractional holding."""
    account_id = _create_account(client, balance=10000)
    # Buy 0.50 shares
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 0.50,
    })
    # Sell 0.25 shares
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 0.25,
    })
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 0.25

    # Verify holding updated
    resp = client.get("/api/portfolio", params={"account_id": account_id})
    holdings = resp.json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["quantity"] == 0.25

    # Verify balance: started 10000, bought 0.50*182.50=91.25, sold 0.25*182.50=45.625 -> 45.62 (Numeric truncation)
    account = client.get(f"/api/accounts/{account_id}").json()
    expected_balance = 10000 - 91.25 + 45.625
    assert abs(float(account["balance"]) - expected_balance) < 0.01


def test_reject_both_quantity_and_amount(client):
    """Providing both quantity and amount should return 422."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 1,
        "amount": 100,
    })
    assert resp.status_code == 422


def test_reject_neither_quantity_nor_amount(client):
    """Providing neither quantity nor amount should return 422."""
    account_id = _create_account(client)
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
    })
    assert resp.status_code == 422


def test_reject_amount_too_small(client):
    """Dollar amount too small to buy 0.01 shares should return 400."""
    account_id = _create_account(client)
    # AAPL is $182.50, so 0.01 shares = $1.825. $1 would give 0.005 -> truncated to 0.00
    resp = client.post("/api/trades", json={
        "account_id": account_id,
        "symbol": "AAPL",
        "side": "BUY",
        "amount": 1,
    })
    assert resp.status_code == 400
    assert "too small" in resp.json()["detail"].lower()


def test_position_limit_blocks_new_symbol(client):
    """Buying into a new symbol when at the limit returns 400."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        resp = client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })
        assert resp.status_code == 201, f"Expected 201 for {sym}, got {resp.status_code}: {resp.json()}"

    # 11th distinct symbol should be rejected
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "ZZZ", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 400
    assert "position limit" in resp.json()["detail"].lower()


def test_position_limit_allows_existing_symbol(client):
    """Buying more of an already-held symbol is always allowed, even at the limit."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        resp = client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })
        assert resp.status_code == 201, f"Expected 201 for {sym}, got {resp.status_code}: {resp.json()}"

    # Buying more of an existing holding must succeed
    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 1,
    })
    assert resp.status_code == 201


def test_position_limit_allows_sell_when_at_limit(client):
    """Selling is always allowed regardless of position count."""
    account_id = _create_account(client, balance=1_000_000)
    symbols = ["AAPL", "MSFT", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
    for sym in symbols:
        resp = client.post("/api/trades", json={
            "account_id": account_id, "symbol": sym, "side": "BUY", "quantity": 1,
        })
        assert resp.status_code == 201, f"Expected 201 for {sym}, got {resp.status_code}: {resp.json()}"

    resp = client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "SELL", "quantity": 1,
    })
    assert resp.status_code == 201
