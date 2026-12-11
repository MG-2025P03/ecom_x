import pytest
from fastapi.testclient import TestClient

from services.user_service.app import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_register_login_me(client):
    r = client.post("/api/users/register", json={"name": "Ada", "email": "Ada@Example.com", "password": "supersecret"})
    assert r.status_code == 201
    assert r.json()["email"] == "ada@example.com" and r.json()["role"] == "CUSTOMER"
    assert "password" not in r.text

    token = client.post("/api/users/login", json={"email": "ada@example.com", "password": "supersecret"}).json()
    me = client.get("/api/users/me", headers={"Authorization": f"Bearer {token['access_token']}"})
    assert me.status_code == 200 and me.json()["name"] == "Ada"


def test_duplicate_email_and_bad_login(client):
    body = {"name": "Bob", "email": "bob@example.com", "password": "supersecret"}
    assert client.post("/api/users/register", json=body).status_code == 201
    assert client.post("/api/users/register", json=body).status_code == 409
    assert client.post("/api/users/login", json={"email": "bob@example.com", "password": "wrong"}).status_code == 401


def test_authorization_rules(client, admin_headers, customer_headers):
    assert client.get("/api/users").status_code == 401                          # no token
    assert client.get("/api/users", headers=customer_headers).status_code == 403  # not admin
    users = client.get("/api/users", headers=admin_headers)
    assert users.status_code == 200 and len(users.json()) >= 11                  # seeded data
    assert client.get("/api/users/1", headers=customer_headers).status_code == 403  # someone else's account


def test_admin_crud(client, admin_headers, customer_headers):
    created = client.post("/api/users/register", json={"name": "Tmp", "email": "tmp@example.com", "password": "supersecret"}).json()
    uid = created["id"]
    token = client.post("/api/users/login", json={"email": "tmp@example.com", "password": "supersecret"}).json()["access_token"]
    upd = client.put(f"/api/users/{uid}", json={"name": "Renamed"}, headers=admin_headers)
    assert upd.status_code == 200 and upd.json()["name"] == "Renamed"
    assert client.delete(f"/api/users/{uid}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/users/{uid}", headers=admin_headers).json()["is_active"] is False
    assert client.get(f"/api/users/{uid}", headers=customer_headers).status_code == 403
    assert client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert all(user["id"] != uid for user in client.get("/api/users", headers=admin_headers).json())
    disabled = client.get("/api/users?include_disabled=true", headers=admin_headers).json()
    assert any(user["id"] == uid and user["disabled_at"] for user in disabled)
    assert client.post("/api/users/login", json={"email": "tmp@example.com", "password": "supersecret"}).status_code == 401
    enabled = client.patch(f"/api/users/{uid}/status", json={"is_active": True}, headers=admin_headers)
    assert enabled.status_code == 200 and enabled.json()["is_active"] is True
    assert enabled.json()["disabled_at"] is not None
