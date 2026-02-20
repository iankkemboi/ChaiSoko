import math
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.auth import get_current_user, require_team_lead
from app.models.user import User
from app.models.business import Business
from app.models.contact import Contact
from app.models.pipeline_stage import PipelineStage
from app.models.product_interest import ProductInterest
from app.models.activity import Activity
from app.schemas.business import (
    BusinessResponse,
    BusinessDetailResponse,
    BusinessUpdate,
    BusinessListResponse,
    PaginatedBusinessResponse,
    ContactResponse,
    ContactCreate,
    ContactUpdate,
    SocialProfileResponse,
    ProductInterestResponse,
    ProductInterestInput,
    PipelineResponse,
    PipelineUpdate,
    ActivityResponse,
    ActivityCreate,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["businesses"])


@router.get("", response_model=PaginatedBusinessResponse)
def list_businesses(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    business_type: Optional[str] = None,
    stage: Optional[str] = None,
    district: Optional[str] = None,
    assigned_to: Optional[UUID] = None,
    priority: Optional[str] = None,
    product_type: Optional[str] = None,
    fit_score_min: Optional[int] = None,
    fit_score_max: Optional[int] = None,
    enrichment_status: Optional[str] = None,
    sort_by: str = Query("created_at", regex="^(name|created_at)$"),
    sort_order: str = Query("desc", regex="^(asc|desc)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Business)

    if search:
        query = query.filter(Business.name.ilike(f"%{search}%"))
    if business_type:
        query = query.filter(Business.business_type == business_type)
    if district:
        query = query.filter(Business.district.ilike(f"%{district}%"))
    if enrichment_status:
        query = query.filter(Business.enrichment_status == enrichment_status)

    # Filter via subqueries to avoid joins that produce duplicates
    if stage or assigned_to or priority:
        ps_filter = db.query(PipelineStage.business_id)
        if stage:
            ps_filter = ps_filter.filter(PipelineStage.stage == stage)
        if assigned_to:
            ps_filter = ps_filter.filter(PipelineStage.assigned_to == assigned_to)
        if priority:
            ps_filter = ps_filter.filter(PipelineStage.priority == priority)
        query = query.filter(Business.id.in_(ps_filter.subquery()))

    if product_type or fit_score_min is not None or fit_score_max is not None:
        pi_filter = db.query(ProductInterest.business_id)
        if product_type:
            pi_filter = pi_filter.filter(ProductInterest.product_type == product_type)
        if fit_score_min is not None:
            pi_filter = pi_filter.filter(ProductInterest.fit_score >= fit_score_min)
        if fit_score_max is not None:
            pi_filter = pi_filter.filter(ProductInterest.fit_score <= fit_score_max)
        query = query.filter(Business.id.in_(pi_filter.subquery()))

    total = query.count()

    sort_col = Business.name if sort_by == "name" else Business.created_at
    if sort_order == "desc":
        query = query.order_by(sort_col.desc().nullslast())
    else:
        query = query.order_by(sort_col.asc().nullsfirst())

    businesses = query.offset((page - 1) * page_size).limit(page_size).all()

    items = []
    for b in businesses:
        ps = b.pipeline_stage
        max_fit = None
        if b.product_interests:
            max_fit = max(pi.fit_score for pi in b.product_interests)

        items.append(
            BusinessListResponse(
                id=b.id,
                name=b.name,
                business_type=b.business_type,
                district=b.district,
                postal_code=b.postal_code,
                website=b.website,
                enrichment_status=b.enrichment_status,
                source=b.source,
                pipeline_stage=ps.stage if ps else None,
                assigned_to_name=ps.assigned_user.name if ps and ps.assigned_user else None,
                priority=ps.priority if ps else None,
                next_action_date=ps.next_action_date if ps else None,
                fit_score=max_fit,
                created_at=b.created_at,
            )
        )

    return PaginatedBusinessResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/{business_id}", response_model=BusinessDetailResponse)
def get_business(
    business_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = (
        db.query(Business)
        .options(
            joinedload(Business.contacts),
            joinedload(Business.social_profiles),
            joinedload(Business.product_interests),
            joinedload(Business.pipeline_stage).joinedload(PipelineStage.assigned_user),
            joinedload(Business.activities).joinedload(Activity.created_by_user),
        )
        .filter(Business.id == business_id)
        .first()
    )
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    pipeline = None
    if business.pipeline_stage:
        ps = business.pipeline_stage
        pipeline = PipelineResponse(
            id=ps.id,
            stage=ps.stage,
            assigned_to=ps.assigned_to,
            assigned_to_name=ps.assigned_user.name if ps.assigned_user else None,
            priority=ps.priority,
            next_action=ps.next_action,
            next_action_date=ps.next_action_date,
            stage_changed_at=ps.stage_changed_at,
        )

    activities = sorted(business.activities, key=lambda a: a.created_at, reverse=True)
    activity_responses = [
        ActivityResponse(
            id=a.id,
            activity_type=a.activity_type,
            description=a.description,
            created_by=a.created_by,
            created_by_name=a.created_by_user.name if a.created_by_user else None,
            created_at=a.created_at,
        )
        for a in activities
    ]

    return BusinessDetailResponse(
        id=business.id,
        name=business.name,
        business_type=business.business_type,
        address=business.address,
        district=business.district,
        postal_code=business.postal_code,
        latitude=business.latitude,
        longitude=business.longitude,
        phone=business.phone,
        website=business.website,
        source_url=business.source_url,
        source=business.source,
        enrichment_status=business.enrichment_status,
        scraped_at=business.scraped_at,
        created_at=business.created_at,
        contacts=business.contacts,
        social_profiles=business.social_profiles,
        product_interests=business.product_interests,
        pipeline=pipeline,
        activities=activity_responses,
    )


@router.patch("/{business_id}", response_model=BusinessResponse)
def update_business(
    business_id: UUID,
    data: BusinessUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    if data.name is not None:
        business.name = data.name
        business.normalized_name = data.name.strip().lower()
    if data.business_type is not None:
        business.business_type = data.business_type

    db.commit()
    db.refresh(business)
    return business


@router.post("/{business_id}/enrich")
def trigger_enrichment(
    business_id: UUID,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    business.enrichment_status = "pending"
    db.commit()
    return {"message": "Enrichment triggered", "business_id": str(business_id)}


# --- Contacts ---

@router.get("/{business_id}/contacts", response_model=list[ContactResponse])
def list_contacts(
    business_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(Contact).filter(Contact.business_id == business_id).all()


@router.post("/{business_id}/contacts", response_model=ContactResponse, status_code=201)
def create_contact(
    business_id: UUID,
    data: ContactCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    contact = Contact(
        business_id=business_id,
        name=data.name,
        role=data.role,
        email=data.email,
        phone=data.phone,
        linkedin_url=data.linkedin_url,
        is_primary=data.is_primary,
        is_manually_overridden=True,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


# --- Pipeline ---

@router.patch("/{business_id}/pipeline", response_model=PipelineResponse)
def update_pipeline(
    business_id: UUID,
    data: PipelineUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    ps = db.query(PipelineStage).filter(PipelineStage.business_id == business_id).first()
    if not ps:
        raise HTTPException(status_code=404, detail="Pipeline stage not found")

    old_stage = ps.stage

    if data.stage is not None:
        ps.stage = data.stage
        from datetime import datetime, timezone
        ps.stage_changed_at = datetime.now(timezone.utc)
    if data.assigned_to is not None:
        ps.assigned_to = data.assigned_to
    if data.priority is not None:
        ps.priority = data.priority
    if data.next_action is not None:
        ps.next_action = data.next_action
    if data.next_action_date is not None:
        ps.next_action_date = data.next_action_date

    if data.stage is not None and data.stage != old_stage:
        activity = Activity(
            business_id=business_id,
            activity_type="stage_changed",
            description=f"Stage changed from {old_stage} to {data.stage}",
            created_by=current_user.id,
        )
        db.add(activity)

    db.commit()
    db.refresh(ps)

    assigned_name = None
    if ps.assigned_to:
        from app.models.user import User as UserModel
        assigned_user = db.query(UserModel).filter(UserModel.id == ps.assigned_to).first()
        assigned_name = assigned_user.name if assigned_user else None

    return PipelineResponse(
        id=ps.id,
        stage=ps.stage,
        assigned_to=ps.assigned_to,
        assigned_to_name=assigned_name,
        priority=ps.priority,
        next_action=ps.next_action,
        next_action_date=ps.next_action_date,
        stage_changed_at=ps.stage_changed_at,
    )


# --- Activities ---

@router.get("/{business_id}/activities", response_model=list[ActivityResponse])
def list_activities(
    business_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    activities = (
        db.query(Activity)
        .options(joinedload(Activity.created_by_user))
        .filter(Activity.business_id == business_id)
        .order_by(Activity.created_at.desc())
        .all()
    )
    return [
        ActivityResponse(
            id=a.id,
            activity_type=a.activity_type,
            description=a.description,
            created_by=a.created_by,
            created_by_name=a.created_by_user.name if a.created_by_user else None,
            created_at=a.created_at,
        )
        for a in activities
    ]


@router.post("/{business_id}/activities", response_model=ActivityResponse, status_code=201)
def create_activity(
    business_id: UUID,
    data: ActivityCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    if data.activity_type == "stage_changed":
        raise HTTPException(status_code=400, detail="stage_changed activities are system-generated only")

    activity = Activity(
        business_id=business_id,
        activity_type=data.activity_type,
        description=data.description,
        created_by=current_user.id,
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)

    return ActivityResponse(
        id=activity.id,
        activity_type=activity.activity_type,
        description=activity.description,
        created_by=activity.created_by,
        created_by_name=current_user.name,
        created_at=activity.created_at,
    )


# --- Product Interests ---

@router.get("/{business_id}/products", response_model=list[ProductInterestResponse])
def list_product_interests(
    business_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(ProductInterest).filter(ProductInterest.business_id == business_id).all()


@router.put("/{business_id}/products", response_model=list[ProductInterestResponse])
def set_product_interests(
    business_id: UUID,
    data: list[ProductInterestInput],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")

    existing = db.query(ProductInterest).filter(ProductInterest.business_id == business_id).all()
    existing_map = {pi.product_type: pi for pi in existing}

    result = []
    incoming_types = set()

    for item in data:
        incoming_types.add(item.product_type)
        if item.product_type in existing_map:
            pi = existing_map[item.product_type]
            if not pi.is_manually_overridden or True:
                pi.fit_score = item.fit_score
                pi.notes = item.notes
                pi.is_manually_overridden = True
            result.append(pi)
        else:
            pi = ProductInterest(
                business_id=business_id,
                product_type=item.product_type,
                fit_score=item.fit_score,
                notes=item.notes,
                is_manually_overridden=True,
            )
            db.add(pi)
            result.append(pi)

    for pt, pi in existing_map.items():
        if pt not in incoming_types:
            db.delete(pi)

    db.commit()
    for pi in result:
        db.refresh(pi)
    return result
