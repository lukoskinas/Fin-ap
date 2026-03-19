def test_search_stocks(client):
    resp = client.get("/api/stocks/search", params={"q": "apple"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["symbol"] == "AAPL"


def test_search_stocks_no_results(client):
    resp = client.get("/api/stocks/search", params={"q": "zzzznotreal"})
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_quote(client):
    resp = client.get("/api/stocks/AAPL/quote")
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "AAPL"
    assert float(data["price"]) == 182.50


def test_get_quote_not_found(client):
    resp = client.get("/api/stocks/ZZZZ/quote")
    assert resp.status_code == 404


def test_get_profile(client):
    resp = client.get("/api/stocks/AAPL/profile")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Apple Inc"
    assert data["exchange"] == "NASDAQ"


def test_get_profile_not_found(client):
    resp = client.get("/api/stocks/ZZZZ/profile")
    assert resp.status_code == 404
