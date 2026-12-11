import base64

import pytest
from fastapi.testclient import TestClient

import services.product_service.app as product_service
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
    assert client.get(f"/products/{pid}?include_disabled=true", headers=admin_headers).json()["is_active"] is False
    assert all(product["id"] != pid for product in client.get("/products").json())
    assert client.get("/products?include_disabled=true").status_code == 403
    assert client.post(f"/internal/products/{pid}/reserve", json={"quantity": 1}, headers=INTERNAL).status_code == 404
    enabled = client.patch(f"/products/{pid}/status", json={"is_active": True}, headers=admin_headers)
    assert enabled.status_code == 200 and enabled.json()["is_active"] is True
    assert enabled.json()["disabled_at"] is not None
    assert client.get(f"/products/{pid}").status_code == 200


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


def test_product_image_url_and_admin_upload(client, admin_headers, customer_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(product_service, "IMAGE_DIR", tmp_path)
    created = client.post(
        "/products",
        json={**NEW, "name": "Image Test Product", "image_url": "https://example.com/product.png"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    product_id = created.json()["id"]
    assert created.json()["image_url"] == "https://example.com/product.png"

    updated = client.put(f"/products/{product_id}", json=NEW, headers=admin_headers)
    assert updated.status_code == 200
    assert updated.json()["image_url"] == "https://example.com/product.png"
    assert client.post(
        "/products",
        json={**NEW, "image_url": "javascript:alert(1)"},
        headers=admin_headers,
    ).status_code == 422

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/r3sAAAAASUVORK5CYII="
    )
    upload_path = f"/products/{product_id}/image"
    assert client.post(upload_path, files={"file": ("product.png", png, "image/png")}).status_code == 401
    assert client.post(
        upload_path,
        files={"file": ("product.png", png, "image/png")},
        headers=customer_headers,
    ).status_code == 403
    assert client.post(
        upload_path,
        files={"file": ("product.svg", b"<svg/>", "image/svg+xml")},
        headers=admin_headers,
    ).status_code == 415

    client.get("/products?limit=200")
    uploaded = client.post(
        upload_path,
        files={"file": ("product.png", png, "image/png")},
        headers=admin_headers,
    )
    assert uploaded.status_code == 200
    image_url = uploaded.json()["image_url"]
    assert image_url.startswith("/product/images/")
    listed = client.get("/products?limit=200").json()
    assert next(item for item in listed if item["id"] == product_id)["image_url"] == image_url
    image = client.get(image_url.removeprefix("/product"))
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content == png


def test_internal_stock_reservation(client):
    assert client.post("/internal/products/5/reserve", json={"quantity": 1}).status_code == 403  # no key
    stock = client.get("/products/5?include_rating=false").json()["stock"]
    assert client.post("/internal/products/5/reserve", json={"quantity": stock + 1}, headers=INTERNAL).status_code == 409
    assert client.post("/internal/products/5/reserve", json={"quantity": 2}, headers=INTERNAL).status_code == 200
    assert client.get("/products/5?include_rating=false").json()["stock"] == stock - 2
    assert client.post("/internal/products/5/release", json={"quantity": 2}, headers=INTERNAL).status_code == 200
    assert client.get("/products/5?include_rating=false").json()["stock"] == stock
