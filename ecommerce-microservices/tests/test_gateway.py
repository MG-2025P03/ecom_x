from fastapi.testclient import TestClient

from gateway.app import app


def test_storefront_and_assets_are_served():
    with TestClient(app) as client:
        page = client.get("/")
        stylesheet = client.get("/assets/styles.css")
        script = client.get("/assets/app.js")

    assert page.status_code == 200
    assert "Common Goods" in page.text
    assert stylesheet.status_code == 200 and "product-grid" in stylesheet.text
    assert script.status_code == 200 and "loadProducts" in script.text
