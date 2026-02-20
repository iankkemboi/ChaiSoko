import uuid
from datetime import datetime, date
from typing import Optional

from sqlalchemy import String, Enum, DateTime, Date, Text, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PipelineStage(Base):
    __tablename__ = "pipeline_stages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False, unique=True
    )
    stage: Mapped[str] = mapped_column(
        Enum(
            "identified", "contacted", "sample_sent",
            "negotiating", "closed_won", "closed_lost",
            name="pipeline_stage_enum",
        ),
        nullable=False,
        default="identified",
    )
    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    priority: Mapped[str] = mapped_column(
        Enum("high", "medium", "low", name="priority_enum"),
        nullable=False,
        default="medium",
    )
    next_action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_action_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    stage_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    business = relationship("Business", back_populates="pipeline_stage")
    assigned_user = relationship("User", back_populates="assigned_pipelines")
