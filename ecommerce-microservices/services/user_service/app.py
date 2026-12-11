"""User & Authentication service: registration, login (JWT), user CRUD."""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, String, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from common.app_factory import create_app
from common.config import Settings
from common.db import add_missing_columns, init_db, make_engine, session_dependency, startup_lock
from common.messaging import USER_QUEUE, emit
from common.security import CurrentUser, build_auth, create_token, hash_password, verify_password

settings = Settings("user-service", 8080)
engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
get_db = session_dependency(SessionLocal)
get_current_user, require_admin, _ = build_auth(settings)

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="CUSTOMER")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    disabled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(pattern=EMAIL, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    email: Optional[str] = Field(None, pattern=EMAIL, max_length=255)
    role: Optional[str] = Field(None, pattern="^(ADMIN|CUSTOMER)$")  # honoured for admins only


class UserStatusIn(BaseModel):
    is_active: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    disabled_at: Optional[datetime]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


router = APIRouter(prefix="/api/users", tags=["users"])


def _self_or_admin(user_id: int, current: CurrentUser) -> None:
    if not current.is_admin and current.id != user_id:
        raise HTTPException(403, "You can only access your own account")


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    user = User(name=body.name, email=email, password_hash=hash_password(body.password), role="CUSTOMER")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    emit(background, settings, USER_QUEUE, "USER_REGISTERED", {"id": user.id, "name": user.name, "email": user.email})
    return user


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")  # same message: no user enumeration
    token = create_token(settings, user.id, user.email, user.role)
    return TokenOut(access_token=token, expires_in=settings.jwt_ttl_minutes * 60)


@router.get("/me", response_model=UserOut)
def me(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.get(User, current.id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account is disabled")
    return user


@router.get("", response_model=List[UserOut])
def list_users(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
               include_disabled: bool = False, _: CurrentUser = Depends(require_admin),
               db: Session = Depends(get_db)):
    stmt = select(User)
    if not include_disabled:
        stmt = stmt.where(User.is_active.is_(True))
    return db.scalars(stmt.order_by(User.id).offset(skip).limit(limit)).all()


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    _self_or_admin(user_id, current)
    user = db.get(User, user_id)
    if not user or (not user.is_active and not current.is_admin):
        raise HTTPException(404, "User not found")
    return user


@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, current: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    _self_or_admin(user_id, current)
    user = db.get(User, user_id)
    if not user or (not user.is_active and not current.is_admin):
        raise HTTPException(404, "User not found")
    if body.name is not None:
        user.name = body.name
    if body.email is not None:
        user.email = body.email.lower()
    if body.role is not None:
        if not current.is_admin:
            raise HTTPException(403, "Only admins can change roles")
        user.role = body.role
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already in use")
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, background: BackgroundTasks, _: CurrentUser = Depends(require_admin),
                db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.is_active:
        user.is_active = False
        user.disabled_at = user.disabled_at or datetime.now(timezone.utc)
        emit(background, settings, USER_QUEUE, "USER_DISABLED",
             {"id": user.id, "name": user.name, "email": user.email})
    db.commit()
    return Response(status_code=204)


@router.patch("/{user_id}/status", response_model=UserOut)
def update_user_status(user_id: int, body: UserStatusIn, background: BackgroundTasks,
                       _: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    changed = user.is_active != body.is_active
    user.is_active = body.is_active
    if not body.is_active:
        user.disabled_at = user.disabled_at or datetime.now(timezone.utc)
    db.commit()
    if changed:
        event = "USER_ENABLED" if body.is_active else "USER_DISABLED"
        emit(background, settings, USER_QUEUE, event, {"id": user.id, "name": user.name, "email": user.email})
    return user


SEED_CUSTOMERS = [
    ("John Kowalski", "john.kowalski@sampledomain.com"), ("Jane Smith", "jane.smith@randomdomain.org"),
    ("Mike Johnson", "mike.johnson@anotherdomain.net"), ("Emily Davis", "emily.davis@uniquedomain.io"),
    ("Robert Brown", "robert.brown@mydomain.info"), ("Linda Wilson", "linda.wilson@specialdomain.biz"),
    ("Paul Miller", "paul.miller@domainname.tv"), ("Nancy Taylor", "nancy.taylor@cooldomain.cc"),
    ("Steven Anderson", "steven.anderson@webdomain.co"), ("Laura White", "laura.white@lastdomain.me"),
]


def seed() -> None:
    """Demo data (the lab's data.sql). Admin: admin@shop.example / admin12345; customers: password123."""
    with SessionLocal() as db:
        if db.scalar(select(func.count(User.id))):
            return
        customer_hash = hash_password("password123")
        db.add(User(name="Shop Admin", email="admin@shop.example", password_hash=hash_password("admin12345"), role="ADMIN"))
        db.add_all([User(name=n, email=e, password_hash=customer_hash, role="CUSTOMER") for n, e in SEED_CUSTOMERS])
        db.commit()


def startup() -> None:
    with startup_lock(engine):
        init_db(engine, Base)
        add_missing_columns(engine, "users", {
            "is_active": "BOOLEAN NOT NULL DEFAULT TRUE",
            "disabled_at": "TIMESTAMP WITH TIME ZONE",
        })
        seed()


app = create_app(settings, "User Service", startup=startup)
app.include_router(router)
