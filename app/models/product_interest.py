import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Enum, DateTime, Integer, Boolean, Text, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ProductInterest(Base):
    __tablename__ = "product_interests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    product_type: Mapped[str] = mapped_column(
        Enum(
            "bulk_leaf", "loose_leaf_retail", "tea_bags",
            "organic_certified", "premium_gift_lines",
            name="product_type_enum",
        ),
        nullable=False,
    )
    fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    is_manually_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    business = relationship("Business", back_populates="product_interests")
