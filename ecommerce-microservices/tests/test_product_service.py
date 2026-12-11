import pytest
from fastapi.testclient import TestClient

from services.product_service.app import app, settings

INTERNAL = {"X-Internal-Key": settings.internal_api_key}
NEW = {"name": "Test Lamp", "description": "desk lamp", "category": "home", "price": 19.9, "stock": 3}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_list_and_search(client):
    assert len(client.get("/products").json()) == 10
    assert [p["name"] for p in client.get("/products/search", params={"q": "mouse"}).json()] == ["Gaming Mouse"]
    cheap = client.get("/products/search", params={"category": "accessories", "max_price": 40, "sort": "price"}).json()
    assert [p["price"] for p in cheap] == sorted(p["price"] for p in cheap) and len(cheap) >= 2


def test_write_requires_admin(client, admin_headers, customer_headers):
    assert client.post("/products", json=NEW).status_code == 401
    assert client.post("/products", json=NEW, headers=customer_headers).status_code == 403
    created = client.post("/products", json=NEW, headers=admin_headers)
    assert created.status_code == 201
    pid = created.json()["id"]
    assert client.put(f"/products/{pid}", json={**NEW, "price": 25}, headers=admin_headers).json()["price"] == 25
    assert client.delete(f"/products/{pid}", headers=admin_headers).status_code == 204
    assert client.get(f"/products/{pid}").status_code == 404


def test_cache_hits_and_eviction(client, admin_headers):
    client.get("/products?limit=7")
    before = client.get("/products/cache/stats", headers=admin_headers).json()
    client.get("/products?limit=7")
    after = client.get("/products/cache/stats", headers=admin_headers).json()
    assert after["hits"] == before["hits"] + 1
    client.post("/products", json=NEW, headers=admin_headers)  # a write evicts everything
    assert client.get("/products/cache/stats", headers=admin_headers).json()["size"] == 0


def test_detail_degrades_gracefully_without_review_service(client):
    detail = client.get("/products/1").json()
    assert detail["name"] and detail["rating"] is None and detail["rating_available"] is False


def test_internal_stock_reservation(client):
    assert client.post("/internal/products/5/reserve", json={"quantity": 1}).status_code == 403  # no key
    stock = client.get("/products/5?include_rating=false").json()["stock"]
    assert client.post("/internal/products/5/reserve", json={"quantity": stock + 1}, headers=INTERNAL).status_code == 409
    assert client.post("/internal/products/5/reserve", json={"quantity": 2}, headers=INTERNAL).status_code == 200
    assert client.get("/products/5?include_rating=false").json()["stock"] == stock - 2
    assert client.post("/internal/products/5/release", json={"quantity": 2}, headers=INTERNAL).status_code == 200
    assert client.get("/products/5?include_rating=false").json()["stock"] == stock
