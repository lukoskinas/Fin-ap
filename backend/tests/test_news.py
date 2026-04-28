def _create_account(client, balance=100000):
    resp = client.post("/api/accounts", json={"name": "Test", "initial_balance": balance})
    return resp.json()["id"]


def test_company_news_returns_articles(client):
    resp = client.get("/api/news/company/AAPL?from_date=2026-03-13&to_date=2026-03-20")
    assert resp.status_code == 200
    data = resp.json()
    assert "articles" in data
    assert len(data["articles"]) > 0
    article = data["articles"][0]
    assert article["headline"] == "Apple releases new product"
    assert article["related"] == "AAPL"
    assert article["category"] == "company"


def test_company_news_unknown_symbol_returns_empty(client):
    resp = client.get("/api/news/company/ZZZZ?from_date=2026-03-13&to_date=2026-03-20")
    assert resp.status_code == 200
    assert resp.json()["articles"] == []


def test_company_news_default_dates(client):
    """from_date and to_date should default when omitted."""
    resp = client.get("/api/news/company/AAPL")
    assert resp.status_code == 200
    assert len(resp.json()["articles"]) > 0


def test_market_news_returns_articles(client):
    resp = client.get("/api/news/market")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["articles"]) > 0
    article = data["articles"][0]
    assert article["headline"] == "Fed holds rates steady"
    assert article["category"] == "market"


def test_market_news_respects_limit(client):
    resp = client.get("/api/news/market?limit=1")
    assert resp.status_code == 200
    assert len(resp.json()["articles"]) <= 1


def test_portfolio_news_with_holdings(client):
    """Portfolio news endpoint returns news for held stocks."""
    account_id = _create_account(client)
    # Buy AAPL so we have a holding
    client.post("/api/trades", json={
        "account_id": account_id, "symbol": "AAPL", "side": "BUY", "quantity": 10
    })
    resp = client.get(f"/api/news/portfolio/{account_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["articles"]) > 0
    assert data["articles"][0]["related"] == "AAPL"


def test_portfolio_news_no_holdings_falls_back_to_market(client):
    """Portfolio news for account with no holdings returns market news."""
    account_id = _create_account(client)
    resp = client.get(f"/api/news/portfolio/{account_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["articles"]) > 0
    # Should be market news since no holdings
    assert data["articles"][0]["category"] == "market"


def test_portfolio_news_invalid_account_404(client):
    resp = client.get("/api/news/portfolio/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
