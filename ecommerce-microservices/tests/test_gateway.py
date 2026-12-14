from fastapi.testclient import TestClient

from gateway.app import MAX_PRODUCT_IMAGE_REQUEST_SIZE, app


def test_storefront_and_assets_are_served():
    with TestClient(app) as client:
        page = client.get("/")
        admin_page = client.get("/admin")
        transactions_page = client.get("/admin/transactions")
        stylesheet = client.get("/assets/styles.css")
        admin_stylesheet = client.get("/assets/admin.css")
        script = client.get("/assets/app.js")
        admin_script = client.get("/assets/admin.js")
        transactions_script = client.get("/assets/transactions.js")
        logo = client.get("/assets/bayong.jpg")

    assert page.status_code == 200
    assert "Bayong ni MG" in page.text
    assert 'src="/assets/bayong.jpg" alt="bay-X"' in page.text
    assert admin_page.status_code == 200
    assert "ADMIN CONSOLE" in admin_page.text
    assert transactions_page.status_code == 200
    assert "activity." in transactions_page.text
    assert "Checked-out items / records" in transactions_page.text
    assert stylesheet.status_code == 200 and "product-grid" in stylesheet.text
    assert "color-scheme: dark" in stylesheet.text
    assert admin_stylesheet.status_code == 200 and "#141815" in admin_stylesheet.text
    assert script.status_code == 200 and "loadProducts" in script.text
    assert admin_script.status_code == 200 and "loadUsers" in admin_script.text
    assert "SHOP_CANCELLED" in admin_script.text and "Shop Cancellation" in admin_script.text
    assert transactions_script.status_code == 200 and "Checkout · Order #" in transactions_script.text
    assert logo.status_code == 200 and logo.headers["content-type"].startswith("image/jpeg")


def test_gateway_rejects_oversized_product_image_uploads():
    with TestClient(app) as client:
        response = client.post(
            "/product/products/1/image",
            content=b"x" * (MAX_PRODUCT_IMAGE_REQUEST_SIZE + 1),
            headers={"Content-Type": "multipart/form-data; boundary=test"},
        )

    assert response.status_code == 413
