import httpx
import pytest
from fastapi.testclient import TestClient

import services.review_service.app as review_app
from tests.conftest import bearer


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        review_app.client, "call",
        lambda *a, **k: httpx.Response(404 if a[2] == "/products/999" else 200, json={}),
    )
    with TestClient(review_app.app) as c:
        yield c


def test_rating_aggregation_and_upsert(client):
    for uid, rating in [(1, 5), (2, 4), (3, 3)]:
        r = client.post("/reviews", json={"product_id": 7, "rating": rating, "comment": "ok"},
                        headers=bearer(uid, f"u{uid}@example.com", "CUSTOMER"))
        assert r.status_code == 201
    summary = client.get("/reviews/product/7/summary").json()
    assert summary["review_count"] == 3 and summary["average_rating"] == 4.0

    again = client.post("/reviews", json={"product_id": 7, "rating": 1}, headers=bearer(1, "u1@example.com", "CUSTOMER"))
    assert again.status_code == 200  # same user -> update, not a second review
    assert client.get("/reviews/product/7/summary").json()["review_count"] == 3


def test_validation_and_unknown_product(client, customer_headers):
    assert client.post("/reviews", json={"product_id": 7, "rating": 6}, headers=customer_headers).status_code == 422
    assert client.post("/reviews", json={"product_id": 999, "rating": 3}, headers=customer_headers).status_code == 404
    assert client.post("/reviews", json={"product_id": 7, "rating": 3}).status_code == 401
