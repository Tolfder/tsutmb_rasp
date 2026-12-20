from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def test_search_empty_query_returns_empty() -> None:
    response = client.get("/search", params={"field": "subject", "q": ""})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_search_unknown_returns_empty() -> None:
    response = client.get("/search", params={"field": "subject", "q": "квантовая"})
    assert response.status_code == 200
    assert response.json()["results"] == []
