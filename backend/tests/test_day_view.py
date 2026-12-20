
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def test_day_view_sunday_has_no_lessons() -> None:
    response = client.get("/groups/0401/1003/day", params={"date_str": "2026-11-15"})
    assert response.status_code == 200
    body = response.json()
    assert body["today"]["note"] == "пар нет"
    assert body["today"]["lessons"] == []


def test_day_view_outside_grid_undefined() -> None:
    response = client.get("/groups/0401/1003/day", params={"date_str": "2026-01-15"})
    assert response.status_code == 200
    body = response.json()
    assert body["parity"] is None
    assert body["parity_label"] == "неделя не определена"


def test_day_view_tomorrow_after_saturday() -> None:
    response = client.get("/groups/0401/1003/day", params={"date_str": "2026-11-14"})
    assert response.status_code == 200
    body = response.json()
    assert body["tomorrow"]["date"] == "2026-11-15"
    assert body["tomorrow"]["weekday_index"] == 7


def test_day_view_tomorrow_after_sunday_is_next_monday() -> None:
    response = client.get("/groups/0401/1003/day", params={"date_str": "2026-11-15"})
    assert response.status_code == 200
    body = response.json()
    assert body["tomorrow"]["date"] == "2026-11-16"
    assert body["tomorrow"]["weekday_index"] == 1
    assert body["tomorrow"]["parity"] == "even"