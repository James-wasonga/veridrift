def test_health_reports_ok_and_paper_only(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["paper_trading_only"] is True
    assert "Not investment advice" in body["disclosure"]
    # Secrets are never exposed: only a configured flag.
    assert set(body["llm"].keys()) == {"provider", "model", "configured"}


def test_unknown_route_returns_typed_error(client):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_404"


def test_workspace_without_dataset(client):
    r = client.get("/api/v1/workspace")
    assert r.status_code == 200
    assert r.json()["health"]["status"] == "ok"
