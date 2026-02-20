from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.pipeline_stage import PipelineStage

router = APIRouter(prefix="/api/v1/pipeline", tags=["pipeline"])


@router.get("")
def get_pipeline(
    stage: Optional[str] = None,
    assigned_to: Optional[UUID] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    business_type: Optional[str] = None,
    district: Optional[str] = None,
    enrichment_status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Business)
        .join(PipelineStage)
        .options(
            joinedload(Business.pipeline_stage).joinedload(PipelineStage.assigned_user),
            joinedload(Business.product_interests),
        )
    )

    if stage:
        query = query.filter(PipelineStage.stage == stage)
    if assigned_to:
        query = query.filter(PipelineStage.assigned_to == assigned_to)
    if priority:
        query = query.filter(PipelineStage.priority == priority)
    if search:
        query = query.filter(Business.name.ilike(f"%{search}%"))
    if business_type:
        query = query.filter(Business.business_type == business_type)
    if district:
        query = query.filter(Business.district.ilike(f"%{district}%"))
    if enrichment_status:
        query = query.filter(Business.enrichment_status == enrichment_status)

    businesses = query.all()

    stages = {
        "identified": [],
        "contacted": [],
        "sample_sent": [],
        "negotiating": [],
        "closed_won": [],
        "closed_lost": [],
    }

    for b in businesses:
        ps = b.pipeline_stage
        if not ps:
            continue

        max_fit = None
        if b.product_interests:
            max_fit = max(pi.fit_score for pi in b.product_interests)

        card = {
            "id": str(b.id),
            "name": b.name,
            "business_type": b.business_type,
            "district": b.district,
            "assigned_to": str(ps.assigned_to) if ps.assigned_to else None,
            "assigned_to_name": ps.assigned_user.name if ps.assigned_user else None,
            "priority": ps.priority,
            "next_action": ps.next_action,
            "next_action_date": str(ps.next_action_date) if ps.next_action_date else None,
            "fit_score": max_fit,
            "stage": ps.stage,
            "stage_changed_at": ps.stage_changed_at.isoformat() if ps.stage_changed_at else None,
        }
        if ps.stage in stages:
            stages[ps.stage].append(card)

    return stages
