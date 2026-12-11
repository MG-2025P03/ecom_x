"""Review & Rating service: one review per user per product, aggregate rating summary."""
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from common.app_factory import create_app
from common.config import Settings
from common.db import init_db, make_engine, session_dependency, startup_lock
from common.http_client import ServiceClient
from common.messaging import REVIEW_QUEUE, emit
from common.security import CurrentUser, build_auth

settings = Settings("review-service", 8083)
engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
get_db = session_dependency(SessionLocal)
get_current_user, _, _ = build_auth(settings)
client = ServiceClient(settings)


class Base(DeclarativeBase):
    pass


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("product_id", "user_id", name="uq_review_product_user"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    user_email: Mapped[str] = mapped_column(String(255))
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ReviewIn(BaseModel):
    product_id: int
    rating: int = Field(ge=1, le=5)
    comment: str = Field("", max_length=2000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    user_id: int
    user_email: str
    rating: int
    comment: str
    created_at: datetime


router = APIRouter(prefix="/reviews", tags=["reviews"])


def ensure_product_exists(product_id: int) -> None:
    # Consistency matters more than availability here: if the product service is down, ServiceUnavailable -> 503.
    resp = client.call("product-service", "GET", f"/products/{product_id}", params={"include_rating": "false"})
    if resp.status_code == 404:
        raise HTTPException(404, "Product not found")
    if resp.status_code >= 500:
        raise HTTPException(503, "Product service error")


@router.post("", response_model=ReviewOut)
def create_or_update_review(body: ReviewIn, background: BackgroundTasks, response: Response,
                            user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_product_exists(body.product_id)
    review = db.scalar(select(Review).where(Review.product_id == body.product_id, Review.user_id == user.id))
    if review:
        review.rating, review.comment = body.rating, body.comment
        response.status_code = 200
    else:
        review = Review(product_id=body.product_id, user_id=user.id, user_email=user.email,
                        rating=body.rating, comment=body.comment)
        db.add(review)
        response.status_code = 201
    db.commit()
    emit(background, settings, REVIEW_QUEUE, "REVIEW_SAVED",
         {"id": review.id, "product_id": review.product_id, "rating": review.rating, "user": user.email})
    return review


@router.get("/mine", response_model=List[ReviewOut])
def my_reviews(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Review).where(Review.user_id == user.id).order_by(Review.id.desc())).all()


@router.get("/product/{product_id}", response_model=List[ReviewOut])
def product_reviews(product_id: int, skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
                    db: Session = Depends(get_db)):
    stmt = select(Review).where(Review.product_id == product_id).order_by(Review.id.desc()).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/product/{product_id}/summary")
def product_rating_summary(product_id: int, db: Session = Depends(get_db)):
    rows = db.execute(
        select(Review.rating, func.count()).where(Review.product_id == product_id).group_by(Review.rating)
    ).all()
    distribution = {str(i): 0 for i in range(1, 6)}
    total = weighted = 0
    for rating, count in rows:
        distribution[str(rating)] = count
        total += count
        weighted += rating * count
    return {
        "product_id": product_id,
        "average_rating": round(weighted / total, 2) if total else 0.0,
        "review_count": total,
        "distribution": distribution,
    }


@router.delete("/{review_id}", status_code=204)
def delete_review(review_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "Review not found")
    if review.user_id != user.id and not user.is_admin:
        raise HTTPException(403, "You can only delete your own review")
    db.delete(review)
    db.commit()
    return Response(status_code=204)


def startup() -> None:
    with startup_lock(engine):
        init_db(engine, Base)


app = create_app(settings, "Review Service", startup=startup)
app.include_router(router)
