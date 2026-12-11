"""Twelve-factor style configuration: everything comes from environment variables."""
import os


def _bool(name: str, default: str = "true") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self, service_name: str, default_port: int):
        self.service_name = service_name
        self.port = int(os.environ.get("PORT", default_port))
        data_dir = os.environ.get("DATA_DIR", ".")
        self.database_url = os.environ.get("DATABASE_URL", f"sqlite:///{data_dir}/{service_name}.db")
        self.consul_url = os.environ.get("CONSUL_URL", "http://localhost:8500").rstrip("/")
        self.rabbitmq_url = os.environ.get("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F")
        self.jwt_secret = os.environ.get("JWT_SECRET", "dev-only-secret-change-me-0123456789abcdef")
        self.jwt_ttl_minutes = int(os.environ.get("JWT_TTL_MINUTES", "60"))
        self.internal_api_key = os.environ.get("INTERNAL_API_KEY", "dev-internal-key")
        self.discovery_enabled = _bool("DISCOVERY_ENABLED")
        self.messaging_enabled = _bool("MESSAGING_ENABLED")
        self.advertise_host = os.environ.get("ADVERTISE_HOST")
