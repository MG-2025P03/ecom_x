"""SQLAlchemy helpers: engine, startup schema creation with retry, and a per-request session dependency."""
import logging
import time
from contextlib import contextmanager

from sqlalchemy import create_engine, text

log = logging.getLogger("db")


def make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


@contextmanager
def startup_lock(engine, key: int = 424242):
    """Serialises schema creation/seeding when several replicas start at once (PostgreSQL advisory lock)."""
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": key})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
            conn.commit()


def init_db(engine, base, retries: int = 30, delay: float = 2.0) -> None:
    for attempt in range(1, retries + 1):
        try:
            base.metadata.create_all(engine)
            return
        except Exception as exc:  # noqa: BLE001 - DB container may still be booting
            log.warning("database not ready (%s) attempt %d/%d", type(exc).__name__, attempt, retries)
            time.sleep(delay)
    raise RuntimeError("database never became available")


def session_dependency(session_factory):
    def get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    return get_db
