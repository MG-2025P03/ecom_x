"""Order service tests with the product service replaced by an in-memory fake (no network needed)."""
import re

import httpx
import pytest
from fastapi.testclient import TestClient

import services.order_service.app as order_app
from tests.conftest import bearer


class FakeProductService:
    def __init__(self):
        self.stock = {1: 5, 2: 1}
        self.calls = []

    def call(self, service, method, path, **kwargs):
        self.calls.append((method, path, kwargs.get("json")))
        if m := re.fullmatch(r"/products/(\d+)", path):
            pid = int(m[1])
            if pid not in self.stock:
                return httpx.Response(404, json={"detail": "nope"})
            return httpx.Response(200, json={"id": pid, "name": f"Product {pid}", "price": 10.0, "stock": self.stock[pid]})
        if m := re.fullmatch(r"/internal/products/(\d+)/(reserve|release)", path):
            pid, action, qty = int(m[1]), m[2], kwargs["json"]["quantity"]
            if action == "reserve":
                if self.stock[pid] < qty:
                    return httpx.Response(409, json={"detail": "Insufficient stock"})
                self.stock[pid] -= qty
            else:
                self.stock[pid] += qty
            return httpx.Response(200, json={})
        raise AssertionError(f"unexpected call {method} {path}")


@pytest.fixture
def fake(monkeypatch):
    f = FakeProductService()
    monkeypatch.setattr(order_app.client, "call", f.call)
    return f


@pytest.fixture
def client():
    with TestClient(order_app.app) as c:
        yield c


def test_cart_checkout_and_cancel(client, fake, customer_headers, admin_headers):
    assert client.post("/cart/items", json={"product_id": 1, "quantity": 2}, headers=customer_headers).status_code == 201
    cart = client.post("/cart/items", json={"product_id": 1, "quantity": 1}, headers=customer_headers).json()
    assert cart["items"][0]["quantity"] == 3 and cart["total"] == 30.0

    order = client.post("/orders", headers=customer_headers)
    assert order.status_code == 201
    body = order.json()
    assert body["total"] == 30.0 and body["status"] == "PLACED" and fake.stock[1] == 2
    assert client.get("/cart", headers=customer_headers).json()["items"] == []  # cart emptied

    # tracking: admin moves it along, invalid jumps are rejected
    assert client.patch(f"/orders/{body['id']}/status", json={"status": "DELIVERED"}, headers=admin_headers).status_code == 409
    assert client.patch(f"/orders/{body['id']}/status", json={"status": "CONFIRMED"}, headers=admin_headers).status_code == 200
    # other customers cannot see it (404, so order ids are not revealed); the owner and admins can
    stranger = bearer(99, "stranger@example.com", "CUSTOMER")
    assert client.get(f"/orders/{body['id']}", headers=stranger).status_code == 404
    assert client.get(f"/orders/{body['id']}", headers=admin_headers).status_code == 200

    cancelled = client.post(f"/orders/{body['id']}/cancel", headers=customer_headers).json()
    assert cancelled["status"] == "CANCELLED" and fake.stock[1] == 5  # stock released
    assert [h["status"] for h in cancelled["history"]] == ["PLACED", "CONFIRMED", "CANCELLED"]


def test_shop_cancellation_releases_stock_and_cannot_cancel_shipped_orders(client, fake, customer_headers, admin_headers):
    client.delete("/cart", headers=customer_headers)
    client.post("/cart/items", json={"product_id": 1, "quantity": 2}, headers=customer_headers)
    first_order = client.post("/orders", headers=customer_headers).json()
    assert fake.stock[1] == 3

    cancelled = client.patch(
        f"/orders/{first_order['id']}/status",
        json={"status": "SHOP_CANCELLED"},
        headers=admin_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "SHOP_CANCELLED"
    assert cancelled.json()["history"][-1]["note"] == "Cancelled by shop"
    assert fake.stock[1] == 5

    client.post("/cart/items", json={"product_id": 1, "quantity": 2}, headers=customer_headers)
    second_order = client.post("/orders", headers=customer_headers).json()
    order_id = second_order["id"]
    assert client.patch(f"/orders/{order_id}/status", json={"status": "CONFIRMED"}, headers=admin_headers).status_code == 200
    assert client.patch(f"/orders/{order_id}/status", json={"status": "SHIPPED"}, headers=admin_headers).status_code == 200
    shipped_stock = fake.stock[1]
    assert client.patch(
        f"/orders/{order_id}/status",
        json={"status": "SHOP_CANCELLED"},
        headers=admin_headers,
    ).status_code == 409
    assert fake.stock[1] == shipped_stock


def test_checkout_fails_cleanly_when_stock_runs_out(client, fake, customer_headers):
    client.delete("/cart", headers=customer_headers)
    client.post("/cart/items", json={"product_id": 1, "quantity": 1}, headers=customer_headers)
    client.post("/cart/items", json={"product_id": 2, "quantity": 1}, headers=customer_headers)
    fake.stock[2] = 0  # sold out between cart and checkout -> validation fails before anything is reserved
    assert client.post("/orders", headers=customer_headers).status_code == 409
    assert fake.stock[1] == 5
    assert not any("/reserve" in c[1] for c in fake.calls)


def test_checkout_requires_items_and_auth(client, fake, customer_headers):
    client.delete("/cart", headers=customer_headers)
    assert client.post("/orders", headers=customer_headers).status_code == 400
    assert client.post("/orders").status_code == 401
