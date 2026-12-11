"""Order & Cart service: cart management, checkout (with stock reservation + compensation), order tracking."""
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from common.app_factory import create_app
from common.config import Settings
from common.db import init_db, make_engine, session_dependency, startup_lock
from common.http_client import ServiceClient
from common.messaging import ORDER_QUEUE, emit
from common.resilience import ServiceUnavailable
from common.security import CurrentUser, build_auth

log = logging.getLogger("order-service")
settings = Settings("order-service", 8082)
engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
get_db = session_dependency(SessionLocal)
get_current_user, require_admin, _ = build_auth(settings)
client = ServiceClient(settings)
INTERNAL = {"X-Internal-Key": settings.internal_api_key}


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_cart_user_product"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    product_id: Mapped[int] = mapped_column(Integer)
    product_name: Mapped[str] = mapped_column(String(255))
    unit_price: Mapped[float] = mapped_column(Float)  # snapshot, re-validated at checkout
    quantity: Mapped[int] = mapped_column(Integer)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(20), default="PLACED")
    total: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    items: Mapped[List["OrderItem"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    history: Mapped[List["OrderEvent"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="OrderEvent.id")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(Integer)
    product_name: Mapped[str] = mapped_column(String(255))
    unit_price: Mapped[float] = mapped_column(Float)
    quantity: Mapped[int] = mapped_column(Integer)


class OrderEvent(Base):  # order tracking: status history
    __tablename__ = "order_events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(1, ge=1, le=100)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: int
    product_name: str
    unit_price: float
    quantity: int


class OrderEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: str
    note: str
    created_at: datetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    status: str
    total: float
    created_at: datetime
    updated_at: datetime
    items: List[OrderItemOut]
    history: List[OrderEventOut]


class StatusIn(BaseModel):
    status: str = Field(pattern="^(CONFIRMED|SHIPPED|DELIVERED|CANCELLED|SHOP_CANCELLED)$")
    note: str = Field("", max_length=255)


TRANSITIONS: Dict[str, Set[str]] = {
    "PLACED": {"CONFIRMED", "CANCELLED", "SHOP_CANCELLED"},
    "CONFIRMED": {"SHIPPED", "CANCELLED", "SHOP_CANCELLED"},
    "SHIPPED": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
    "SHOP_CANCELLED": set(),
}


def fetch_product(product_id: int) -> dict:
    resp = client.call("product-service", "GET", f"/products/{product_id}", params={"include_rating": "false"})
    if resp.status_code == 404:
        raise HTTPException(404, f"Product {product_id} not found")
    if resp.status_code >= 500:
        raise HTTPException(503, "Product service error")
    return resp.json()


def release_stock(reserved: List[tuple]) -> None:
    """Compensating action (saga-style). Best effort; anything that fails here needs manual reconciliation."""
    for product_id, quantity in reserved:
        try:
            client.call("product-service", "POST", f"/internal/products/{product_id}/release",
                        json={"quantity": quantity}, headers=INTERNAL)
        except ServiceUnavailable:
            log.error("COULD NOT RELEASE %s x product %s - reconcile manually", quantity, product_id)


def cart_view(db: Session, user_id: int) -> dict:
    rows = db.scalars(select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.id)).all()
    items = [{"product_id": r.product_id, "product_name": r.product_name, "unit_price": r.unit_price,
              "quantity": r.quantity, "subtotal": round(r.unit_price * r.quantity, 2)} for r in rows]
    return {"items": items, "total": round(sum(i["subtotal"] for i in items), 2)}


cart = APIRouter(prefix="/cart", tags=["cart"])
orders = APIRouter(prefix="/orders", tags=["orders"])


@cart.get("")
def get_cart(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return cart_view(db, user.id)


@cart.post("/items", status_code=201)
def add_to_cart(body: CartItemIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    product = fetch_product(body.product_id)
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == body.product_id))
    new_quantity = (item.quantity if item else 0) + body.quantity
    if product["stock"] < new_quantity:
        raise HTTPException(409, f"Only {product['stock']} of '{product['name']}' in stock")
    if item:
        item.quantity, item.unit_price, item.product_name = new_quantity, product["price"], product["name"]
    else:
        db.add(CartItem(user_id=user.id, product_id=body.product_id, product_name=product["name"],
                        unit_price=product["price"], quantity=new_quantity))
    db.commit()
    return cart_view(db, user.id)


@cart.delete("/items/{product_id}")
def remove_from_cart(product_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id))
    if not item:
        raise HTTPException(404, "Item not in cart")
    db.delete(item)
    db.commit()
    return cart_view(db, user.id)


@cart.delete("")
def clear_cart(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    for item in db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all():
        db.delete(item)
    db.commit()
    return cart_view(db, user.id)


@orders.post("", response_model=OrderOut, status_code=201)
def checkout(background: BackgroundTasks, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    cart_items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    if not cart_items:
        raise HTTPException(400, "Cart is empty")

    # 1) validate against the product service (source of truth for price and stock)
    priced = []
    for ci in cart_items:
        product = fetch_product(ci.product_id)
        if product["stock"] < ci.quantity:
            raise HTTPException(409, f"Insufficient stock for '{product['name']}' (available: {product['stock']})")
        priced.append((ci, product))

    # 2) reserve stock, 3) persist order. If anything fails, compensate by releasing what was reserved.
    reserved: List[tuple] = []
    try:
        for ci, product in priced:
            resp = client.call("product-service", "POST", f"/internal/products/{ci.product_id}/reserve",
                               json={"quantity": ci.quantity}, headers=INTERNAL)
            if resp.status_code != 200:
                raise HTTPException(409, f"Could not reserve '{product['name']}': {resp.json().get('detail', resp.text)}")
            reserved.append((ci.product_id, ci.quantity))
        order = Order(user_id=user.id, status="PLACED",
                      total=round(sum(p["price"] * ci.quantity for ci, p in priced), 2))
        order.items = [OrderItem(product_id=ci.product_id, product_name=p["name"], unit_price=p["price"],
                                 quantity=ci.quantity) for ci, p in priced]
        order.history = [OrderEvent(status="PLACED", note="Order placed")]
        db.add(order)
        for ci, _ in priced:
            db.delete(ci)
        db.commit()
    except Exception:
        db.rollback()
        release_stock(reserved)
        raise

    emit(background, settings, ORDER_QUEUE, "ORDER_PLACED",
         {"order_id": order.id, "user_id": user.id, "total": order.total, "items": len(order.items)})
    return order


def _load_order(db: Session, order_id: int, user: CurrentUser) -> Order:
    order = db.get(Order, order_id)
    if not order or (order.user_id != user.id and not user.is_admin):
        raise HTTPException(404, "Order not found")  # 404 (not 403) so ids of other users aren't revealed
    return order


def _apply_status(order: Order, new_status: str, note: str, db: Session, background: BackgroundTasks) -> None:
    if new_status not in TRANSITIONS[order.status]:
        raise HTTPException(409, f"Cannot move order from {order.status} to {new_status}")
    if new_status in {"CANCELLED", "SHOP_CANCELLED"}:
        release_stock([(i.product_id, i.quantity) for i in order.items])
    previous = order.status
    order.status = new_status
    default_note = "Cancelled by shop" if new_status == "SHOP_CANCELLED" else f"{previous} -> {new_status}"
    order.history.append(OrderEvent(status=new_status, note=note or default_note))
    db.commit()
    emit(background, settings, ORDER_QUEUE, "ORDER_STATUS_CHANGED",
         {"order_id": order.id, "user_id": order.user_id, "from": previous, "to": new_status})


@orders.get("", response_model=List[OrderOut])
def list_orders(all: bool = Query(False, description="admins only"), skip: int = 0,
                limit: int = Query(50, ge=1, le=200), user: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    stmt = select(Order).order_by(Order.id.desc()).offset(skip).limit(limit)
    if not (all and user.is_admin):
        stmt = stmt.where(Order.user_id == user.id)
    return db.scalars(stmt).all()


@orders.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return _load_order(db, order_id, user)


@orders.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: int, background: BackgroundTasks, user: CurrentUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    order = _load_order(db, order_id, user)
    _apply_status(order, "CANCELLED", "Cancelled by " + ("admin" if user.is_admin else "customer"), db, background)
    return order


@orders.patch("/{order_id}/status", response_model=OrderOut)
def update_status(order_id: int, body: StatusIn, background: BackgroundTasks,
                  _: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    _apply_status(order, body.status, body.note, db, background)
    return order


def startup() -> None:
    with startup_lock(engine):
        init_db(engine, Base)


app = create_app(settings, "Order & Cart Service", startup=startup)
app.include_router(cart)
app.include_router(orders)
