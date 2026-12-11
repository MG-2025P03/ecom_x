"""Product service: CRUD, search, caching, stock reservation (internal), rating enrichment."""
import hmac
import logging
import os
import time
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Float, Integer, String, Text, func, or_, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from common.app_factory import create_app
from common.cache import StatsCache
from common.config import Settings
from common.db import init_db, make_engine, session_dependency, startup_lock
from common.http_client import ServiceClient
from common.messaging import PRODUCT_QUEUE, emit
from common.resilience import ServiceUnavailable
from common.security import CurrentUser, build_auth

log = logging.getLogger("product-service")
settings = Settings("product-service", 8081)
engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
get_db = session_dependency(SessionLocal)
_, require_admin = build_auth(settings)
client = ServiceClient(settings)
cache = StatsCache(maxsize=500, ttl=600)
# Set SLOW_QUERY_SECONDS=5 to reproduce the lab's "first call takes 5 seconds, then it's cached" demo.
SLOW_QUERY_SECONDS = float(os.environ.get("SLOW_QUERY_SECONDS", "0"))


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), index=True, default="general")
    price: Mapped[float] = mapped_column(Float)
    stock: Mapped[int] = mapped_column(Integer, default=0)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    category: str = Field("general", max_length=100)
    price: float = Field(gt=0)
    stock: int = Field(0, ge=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    category: str
    price: float
    stock: int


class ProductDetail(ProductOut):
    rating: Optional[dict] = None
    rating_available: bool = False


class QuantityIn(BaseModel):
    quantity: int = Field(gt=0)


def _dict(p: Product) -> dict:
    return ProductOut.model_validate(p).model_dump()


def fetch_rating(product_id: int) -> Optional[dict]:
    """Aggregate rating from the review service. Graceful degradation: product data is still served if it's down."""
    try:
        resp = client.call("review-service", "GET", f"/reviews/product/{product_id}/summary")
        if resp.status_code == 200:
            return resp.json()
    except ServiceUnavailable as exc:
        log.warning("rating for product %s unavailable: %s", product_id, exc)
    return None


router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=List[ProductOut])
def list_products(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    key = ("list", skip, limit)
    cached = cache.get(key)
    if cached is not None:
        return cached
    if SLOW_QUERY_SECONDS:
        time.sleep(SLOW_QUERY_SECONDS)
    rows = db.scalars(select(Product).order_by(Product.id).offset(skip).limit(limit)).all()
    data = [_dict(r) for r in rows]
    cache.set(key, data)
    return data


@router.get("/search", response_model=List[ProductOut])
def search_products(
    q: Optional[str] = Query(None, description="text in name or description"),
    category: Optional[str] = None,
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    sort: str = Query("id", pattern="^(id|name|price)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(Product)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.description.ilike(like)))
    if category:
        stmt = stmt.where(func.lower(Product.category) == category.lower())
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    column = getattr(Product, sort)
    stmt = stmt.order_by(column.desc() if order == "desc" else column.asc()).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/cache/stats")
def cache_stats(_: CurrentUser = Depends(require_admin)):
    return cache.stats()


@router.get("/{product_id}", response_model=ProductDetail)
def get_product(product_id: int, include_rating: bool = True, db: Session = Depends(get_db)):
    data = cache.get(("one", product_id))
    if data is None:
        product = db.get(Product, product_id)
        if not product:
            raise HTTPException(404, "Product not found")
        data = _dict(product)
        cache.set(("one", product_id), data)
    result = dict(data)
    if include_rating:
        rating = fetch_rating(product_id)
        result["rating"], result["rating_available"] = rating, rating is not None
    return result


@router.post("", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, background: BackgroundTasks, _: CurrentUser = Depends(require_admin),
                   db: Session = Depends(get_db)):
    product = Product(**body.model_dump())
    db.add(product)
    db.commit()
    cache.clear()  # like @CacheEvict(allEntries = true)
    emit(background, settings, PRODUCT_QUEUE, "PRODUCT_CREATED",
         {"id": product.id, "name": product.name, "price": product.price})
    return product


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductIn, background: BackgroundTasks,
                   _: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    for field, value in body.model_dump().items():
        setattr(product, field, value)
    db.commit()
    cache.clear()
    emit(background, settings, PRODUCT_QUEUE, "PRODUCT_UPDATED",
         {"id": product.id, "name": product.name, "price": product.price})
    return product


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int, background: BackgroundTasks, _: CurrentUser = Depends(require_admin),
                   db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    name = product.name
    db.delete(product)
    db.commit()
    cache.clear()
    emit(background, settings, PRODUCT_QUEUE, "PRODUCT_DELETED", {"id": product_id, "name": name})
    return Response(status_code=204)


# ---- internal API (service-to-service only; protected by a shared key, blocked at the gateway) ----------------
def require_internal_key(x_internal_key: Optional[str] = Header(None)) -> None:
    if not x_internal_key or not hmac.compare_digest(x_internal_key, settings.internal_api_key):
        raise HTTPException(403, "Internal endpoint")


internal = APIRouter(prefix="/internal/products", tags=["internal"], dependencies=[Depends(require_internal_key)])


@internal.post("/{product_id}/reserve")
def reserve_stock(product_id: int, body: QuantityIn, db: Session = Depends(get_db)):
    # Atomic conditional decrement: two concurrent orders can never oversell.
    result = db.execute(
        update(Product).where(Product.id == product_id, Product.stock >= body.quantity)
        .values(stock=Product.stock - body.quantity)
    )
    db.commit()
    if result.rowcount == 0:
        if not db.get(Product, product_id):
            raise HTTPException(404, "Product not found")
        raise HTTPException(409, "Insufficient stock")
    cache.clear()
    return {"product_id": product_id, "reserved": body.quantity}


@internal.post("/{product_id}/release")
def release_stock(product_id: int, body: QuantityIn, db: Session = Depends(get_db)):
    result = db.execute(update(Product).where(Product.id == product_id).values(stock=Product.stock + body.quantity))
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "Product not found")
    cache.clear()
    return {"product_id": product_id, "released": body.quantity}


SEED = [
    ("Laptop Pro 15\"", "15\" Laptop with high-resolution display and fast processor", "computers", 1200.0, 15),
    ("Wireless Headphones", "Noise-cancelling wireless headphones with long battery life", "audio", 80.5, 40),
    ("Smartphone X10", "Latest X10 smartphone with OLED display and dual cameras", "phones", 700.0, 25),
    ("Ergonomic Keyboard", "Comfortable keyboard designed for long hours of use", "accessories", 45.99, 60),
    ("Gaming Mouse", "High-precision gaming mouse with customizable RGB lighting", "accessories", 35.75, 80),
    ("4K Monitor 27\"", "27 inch 4K IPS monitor with USB-C docking", "computers", 329.0, 12),
    ("Bluetooth Speaker", "Portable waterproof speaker with 20h battery", "audio", 59.9, 50),
    ("Smartwatch S2", "Fitness tracking smartwatch with GPS", "wearables", 149.0, 30),
    ("Webcam HD", "1080p webcam with built-in microphone", "accessories", 49.0, 45),
    ("USB-C Hub Adapter", "Multi-port USB-C hub adapter with HDMI, Ethernet, and SD card reader", "accessories", 25.5, 100),
]


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(func.count(Product.id))):
            return
        db.add_all([Product(name=n, description=d, category=c, price=p, stock=s) for n, d, c, p, s in SEED])
        db.commit()


def startup() -> None:
    with startup_lock(engine):
        init_db(engine, Base)
        seed()


app = create_app(settings, "Product Service", startup=startup)
app.include_router(router)
app.include_router(internal)
