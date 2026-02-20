from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.auth import get_current_user, require_team_lead
from app.models.user import User
from app.models.scrape_job import ScrapeJob
from app.models.business import Business
from app.schemas.scrape_job import ScrapeJobCreate, ScrapeJobResponse
from app.schemas.business import BusinessResponse

router = APIRouter(prefix="/api/v1/scrape-jobs", tags=["scrape-jobs"])


@router.post("", response_model=ScrapeJobResponse, status_code=201)
def create_scrape_job(
    data: ScrapeJobCreate,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    search_query = data.search_query or f"Scrape {', '.join(data.categories)} in Berlin"
    if data.district:
        search_query += f" ({data.district})"

    job = ScrapeJob(
        triggered_by=current_user.id,
        source=data.source,
        search_query=search_query,
        categories=data.categories,
        district=data.district,
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    return ScrapeJobResponse(
        id=job.id,
        triggered_by=job.triggered_by,
        triggered_by_name=current_user.name,
        source=job.source,
        search_query=job.search_query,
        categories=job.categories,
        district=job.district,
        status=job.status,
        leads_found=job.leads_found,
        duplicates_skipped=job.duplicates_skipped,
        enrichment_success=job.enrichment_success,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_log=job.error_log,
        created_at=job.created_at,
    )


@router.get("", response_model=list[ScrapeJobResponse])
def list_scrape_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jobs = (
        db.query(ScrapeJob)
        .options(joinedload(ScrapeJob.triggered_by_user))
        .order_by(ScrapeJob.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    results = []
    for job in jobs:
        error_log = job.error_log if current_user.role == "team_lead" else None
        results.append(
            ScrapeJobResponse(
                id=job.id,
                triggered_by=job.triggered_by,
                triggered_by_name=job.triggered_by_user.name if job.triggered_by_user else None,
                source=job.source,
                search_query=job.search_query,
                categories=job.categories,
                district=job.district,
                status=job.status,
                leads_found=job.leads_found,
                duplicates_skipped=job.duplicates_skipped,
                enrichment_success=job.enrichment_success,
                started_at=job.started_at,
                completed_at=job.completed_at,
                error_log=error_log,
                created_at=job.created_at,
            )
        )
    return results


@router.get("/{job_id}", response_model=ScrapeJobResponse)
def get_scrape_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = (
        db.query(ScrapeJob)
        .options(joinedload(ScrapeJob.triggered_by_user))
        .filter(ScrapeJob.id == job_id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Scrape job not found")

    error_log = job.error_log if current_user.role == "team_lead" else None
    return ScrapeJobResponse(
        id=job.id,
        triggered_by=job.triggered_by,
        triggered_by_name=job.triggered_by_user.name if job.triggered_by_user else None,
        source=job.source,
        search_query=job.search_query,
        categories=job.categories,
        district=job.district,
        status=job.status,
        leads_found=job.leads_found,
        duplicates_skipped=job.duplicates_skipped,
        enrichment_success=job.enrichment_success,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_log=error_log,
        created_at=job.created_at,
    )


@router.get("/{job_id}/businesses", response_model=list[BusinessResponse])
def get_job_businesses(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ScrapeJob).filter(ScrapeJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Scrape job not found")

    businesses = db.query(Business).filter(Business.scrape_job_id == job_id).all()
    return businesses
