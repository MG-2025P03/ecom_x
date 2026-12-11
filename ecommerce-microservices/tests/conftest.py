import os
import tempfile

# Must run before any service module is imported: separate SQLite files, no Consul, no RabbitMQ.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="shop-tests-")
os.environ["DISCOVERY_ENABLED"] = "false"
os.environ["MESSAGING_ENABLED"] = "false"

import pytest  # noqa: E402

from common.config import Settings  # noqa: E402
from common.security import create_token  # noqa: E402

_settings = Settings("tests", 0)


def bearer(user_id: int, email: str, role: str) -> dict:
    return {"Authorization": f"Bearer {create_token(_settings, user_id, email, role)}"}


@pytest.fixture
def admin_headers():
    return bearer(1, "admin@shop.example", "ADMIN")


@pytest.fixture
def customer_headers():
    return bearer(42, "customer@example.com", "CUSTOMER")
