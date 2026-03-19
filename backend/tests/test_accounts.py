def test_create_account(client):
    resp = client.post("/api/accounts", json={"name": "Test", "initial_balance": 100000})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test"
    assert float(data["balance"]) == 100000.0
    assert "id" in data


def test_list_accounts(client):
    client.post("/api/accounts", json={"name": "A", "initial_balance": 1000})
    client.post("/api/accounts", json={"name": "B", "initial_balance": 2000})
    resp = client.get("/api/accounts")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_get_account(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 5000})
    account_id = create.json()["id"]
    resp = client.get(f"/api/accounts/{account_id}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Test"


def test_get_account_not_found(client):
    resp = client.get("/api/accounts/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_delete_account(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 1000})
    account_id = create.json()["id"]
    resp = client.delete(f"/api/accounts/{account_id}")
    assert resp.status_code == 204
    resp = client.get(f"/api/accounts/{account_id}")
    assert resp.status_code == 404


def test_get_account_summary(client):
    create = client.post("/api/accounts", json={"name": "Test", "initial_balance": 100000})
    account_id = create.json()["id"]
    resp = client.get(f"/api/accounts/{account_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert float(data["balance"]) == 100000.0
    assert float(data["portfolio_value"]) == 0.0
    assert float(data["total_pnl"]) == 0.0


def test_create_account_invalid(client):
    resp = client.post("/api/accounts", json={"name": "", "initial_balance": 100})
    assert resp.status_code == 422
    resp = client.post("/api/accounts", json={"name": "Test", "initial_balance": -100})
    assert resp.status_code == 422
