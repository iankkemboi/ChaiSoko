import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Enum, DateTime, Float, ForeignKey, func, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        UniqueConstraint("normalized_name", "postal_code", name="uq_business_name_postal"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scrape_job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("scrape_jobs.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(500), nullable=False)
    business_type: Mapped[str] = mapped_column(
        Enum(
            "tea_shop", "concept_store", "bio_supermarket", "health_food_store",
            "organic_wholesaler", "supermarket", "hotel", "restaurant",
            "gift_shop", "other",
            name="buyer_category",
        ),
        nullable=False,
    )
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    district: Mapped[str] = mapped_column(String(255), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(10), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    source: Mapped[str] = mapped_column(
        Enum("openstreetmap", "gelbe_seiten", "google_maps", "manual", name="data_source"),
        nullable=False,
    )
    enrichment_status: Mapped[str] = mapped_column(
        Enum("pending", "success", "partial", "failed", name="enrichment_status_enum"),
        nullable=False,
        default="pending",
    )
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    scrape_job = relationship("ScrapeJob", back_populates="businesses")
    contacts = relationship("Contact", back_populates="business", cascade="all, delete-orphan")
    social_profiles = relationship("SocialProfile", back_populates="business", cascade="all, delete-orphan")
    product_interests = relationship("ProductInterest", back_populates="business", cascade="all, delete-orphan")
    pipeline_stage = relationship("PipelineStage", back_populates="business", uselist=False, cascade="all, delete-orphan")
    activities = relationship("Activity", back_populates="business", cascade="all, delete-orphan")
