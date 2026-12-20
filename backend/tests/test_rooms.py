from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.room_occupancy import normalize_room_code

client = TestClient(app)


def test_normalize_room_code_ignores_spaces_and_hyphens() -> None:
    assert normalize_room_code("501 - К9") == normalize_room_code("501-К9")


def test_room_occupancy_unknown_room_empty() -> None:
    response = client.get(
        "/rooms/occupancy",
        params={"code": "999-К99", "date_str": "2026-11-10"},
    )
    assert response.status_code == 200
    assert response.json()["matches"] == []