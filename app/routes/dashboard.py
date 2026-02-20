from datetime import datetime, timedelta, timezone, date

from fastapi import APIRouter, Depends
from sqlalchemy import func, and_
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.pipeline_stage import PipelineStage
from app.models.scrape_job import ScrapeJob
from app.schemas.dashboard import (
    DashboardResponse,
    PipelineFunnelItem,
    CategoryBreakdownItem,
    ScrapeActivityItem,
    MyLeadItem,
    OverdueActionItem,
)

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Pipeline funnel
    pipeline_counts = (
        db.query(PipelineStage.stage, func.count(PipelineStage.id))
        .group_by(PipelineStage.stage)
        .all()
    )
    pipeline_funnel = [PipelineFunnelItem(stage=s, count=c) for s, c in pipeline_counts]

    # Leads by category
    category_counts = (
        db.query(Business.business_type, func.count(Business.id))
        .group_by(Business.business_type)
        .all()
    )
    leads_by_category = [CategoryBreakdownItem(category=c, count=n) for c, n in category_counts]

    # Scrape activity (last 30 days)
    thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
    scrape_jobs = (
        db.query(
            func.date(ScrapeJob.created_at).label("day"),
            func.count(ScrapeJob.id),
        )
        .filter(ScrapeJob.created_at >= thirty_days_ago)
        .group_by(func.date(ScrapeJob.created_at))
        .order_by(func.date(ScrapeJob.created_at))
        .all()
    )
    scrape_activity = [ScrapeActivityItem(date=str(d), jobs_count=c) for d, c in scrape_jobs]

    # My leads (assigned to current user, not closed)
    my_leads_query = (
        db.query(Business)
        .join(PipelineStage)
        .filter(
            PipelineStage.assigned_to == current_user.id,
            ~PipelineStage.stage.in_(["closed_won", "closed_lost"]),
        )
        .limit(20)
        .all()
    )
    my_leads = [
        MyLeadItem(
            id=b.id,
            name=b.name,
            business_type=b.business_type,
            district=b.district,
            stage=b.pipeline_stage.stage,
            priority=b.pipeline_stage.priority,
            next_action_date=b.pipeline_stage.next_action_date,
        )
        for b in my_leads_query
    ]

    # Overdue actions
    today = date.today()
    overdue_query = (
        db.query(Business)
        .join(PipelineStage)
        .filter(
            PipelineStage.next_action_date < today,
            ~PipelineStage.stage.in_(["closed_won", "closed_lost"]),
        )
        .all()
    )
    overdue_actions = []
    for b in overdue_query:
        ps = b.pipeline_stage
        assigned_name = None
        if ps.assigned_user:
            assigned_name = ps.assigned_user.name
        overdue_actions.append(
            OverdueActionItem(
                id=b.id,
                name=b.name,
                business_type=b.business_type,
                next_action=ps.next_action,
                next_action_date=ps.next_action_date,
                stage=ps.stage,
                assigned_to_name=assigned_name,
            )
        )

    total_leads = db.query(func.count(Business.id)).scalar() or 0
    total_enriched = (
        db.query(func.count(Business.id))
        .filter(Business.enrichment_status.in_(["success", "partial"]))
        .scalar()
        or 0
    )

    return DashboardResponse(
        pipeline_funnel=pipeline_funnel,
        leads_by_category=leads_by_category,
        scrape_activity=scrape_activity,
        my_leads=my_leads,
        overdue_actions=overdue_actions,
        total_leads=total_leads,
        total_enriched=total_enriched,
    )
