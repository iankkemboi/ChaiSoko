import asyncio
import logging
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.scrape_job import ScrapeJob
from app.models.business import Business
from app.models.contact import Contact
from app.models.social_profile import SocialProfile
from app.models.pipeline_stage import PipelineStage
from app.scraper.osm_scraper import scrape_osm
from app.scraper.enricher import enrich_business

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def normalize_name(name: str) -> str:
    return name.strip().lower()


MAX_ENRICHMENTS_PER_JOB = 200
JOB_TIMEOUT_SECONDS = 600  # 10 minutes hard cap


async def process_job(job_id, db: Session):
    job = db.query(ScrapeJob).filter(ScrapeJob.id == job_id).first()
    if not job:
        logger.error(f"Job {job_id} not found")
        return

    logger.info(f"[WORKER] === Starting job {job_id} ===")
    logger.info(f"[WORKER] Source: {job.source}, Categories: {job.categories}, District: {job.district}")
    logger.info(f"[WORKER] Search query: {job.search_query}")

    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    db.commit()

    leads_found = 0
    duplicates_skipped = 0
    enrichment_success = 0
    enrichments_done = 0
    errors = []
    job_start_time = time.time()

    try:
        if job.source == "openstreetmap":
            logger.info("[WORKER] Calling OSM scraper...")
            raw_leads = await scrape_osm(job.categories, job.district)
            logger.info(f"[WORKER] OSM scraper returned {len(raw_leads)} leads")
        else:
            raw_leads = []
            logger.warning(f"[WORKER] Source '{job.source}' not implemented")
            errors.append(f"Source {job.source} not yet implemented")

        logger.info(f"[WORKER] Processing {len(raw_leads)} raw leads...")
        for i, lead_data in enumerate(raw_leads):
            try:
                norm_name = normalize_name(lead_data["name"])
                postal = lead_data.get("postal_code", "")

                existing = (
                    db.query(Business)
                    .filter(Business.normalized_name == norm_name, Business.postal_code == postal)
                    .first()
                )
                if existing:
                    duplicates_skipped += 1
                    logger.debug(f"[WORKER] Duplicate skipped: {lead_data['name']} ({postal})")
                    continue

                business = Business(
                    scrape_job_id=job.id,
                    name=lead_data["name"],
                    normalized_name=norm_name,
                    business_type=lead_data.get("business_type", "other"),
                    address=lead_data.get("address", "Berlin"),
                    district=lead_data.get("district", "Berlin"),
                    postal_code=postal or "10000",
                    latitude=lead_data.get("latitude"),
                    longitude=lead_data.get("longitude"),
                    phone=lead_data.get("phone"),
                    website=lead_data.get("website"),
                    source_url=lead_data.get("source_url"),
                    source=job.source,
                    enrichment_status="pending",
                )
                db.add(business)
                db.flush()

                pipeline = PipelineStage(
                    business_id=business.id,
                    stage="identified",
                    priority="medium",
                )
                db.add(pipeline)
                db.commit()

                leads_found += 1
                logger.info(f"[WORKER] [{i+1}/{len(raw_leads)}] Saved: {business.name} (type={business.business_type}, district={business.district})")

                # Enrichment (cap per job and respect timeout)
                elapsed = time.time() - job_start_time
                if enrichments_done >= MAX_ENRICHMENTS_PER_JOB:
                    logger.info(f"[WORKER] Enrichment cap ({MAX_ENRICHMENTS_PER_JOB}) reached, skipping remaining")
                    business.enrichment_status = "skipped"
                    db.commit()
                    continue
                if elapsed > JOB_TIMEOUT_SECONDS:
                    logger.warning(f"[WORKER] Job timeout ({JOB_TIMEOUT_SECONDS}s) reached after {leads_found} leads")
                    break

                try:
                    logger.info(f"[WORKER] Enriching {business.name} (website={business.website}, phone={business.phone})")
                    enrichment_data = await enrich_business(
                        website=business.website,
                        osm_phone=business.phone,
                        osm_email=lead_data.get("email"),
                    )
                    enrichments_done += 1

                    for contact_data in enrichment_data.get("contacts", []):
                        contact = Contact(
                            business_id=business.id,
                            name=contact_data.get("name"),
                            role=contact_data.get("role"),
                            email=contact_data.get("email"),
                            phone=contact_data.get("phone"),
                            is_primary=True,
                        )
                        db.add(contact)

                    VALID_PLATFORMS = {"instagram", "facebook", "linkedin", "google_business"}
                    for sp_data in enrichment_data.get("social_profiles", []):
                        if sp_data["platform"] not in VALID_PLATFORMS:
                            continue
                        sp = SocialProfile(
                            business_id=business.id,
                            platform=sp_data["platform"],
                            url=sp_data["url"],
                        )
                        db.add(sp)

                    business.enrichment_status = enrichment_data.get("status", "failed")
                    if enrichment_data.get("status") in ("success", "partial"):
                        enrichment_success += 1

                    db.commit()

                except Exception as e:
                    logger.warning(f"Enrichment failed for {business.name}: {e}")
                    business.enrichment_status = "failed"
                    db.commit()


            except Exception as e:
                logger.error(f"Error processing lead {lead_data.get('name', 'unknown')}: {e}")
                errors.append(str(e))
                db.rollback()

        job.status = "completed"
        job.leads_found = leads_found
        job.duplicates_skipped = duplicates_skipped
        job.enrichment_success = enrichment_success
        job.completed_at = datetime.now(timezone.utc)
        if errors:
            job.error_log = "\n".join(errors[:50])
        db.commit()
        logger.info(f"[WORKER] === Job {job_id} COMPLETED ===")
        logger.info(f"[WORKER] Results: {leads_found} new leads, {duplicates_skipped} duplicates, {enrichment_success} enriched")
        if errors:
            logger.warning(f"[WORKER] {len(errors)} errors encountered")

    except Exception as e:
        logger.error(f"[WORKER] === Job {job_id} FAILED ===")
        logger.error(f"[WORKER] Error: {type(e).__name__}: {e}")
        job.status = "failed"
        job.error_log = str(e)
        job.completed_at = datetime.now(timezone.utc)
        job.leads_found = leads_found
        job.duplicates_skipped = duplicates_skipped
        job.enrichment_success = enrichment_success
        db.commit()


async def poll_jobs():
    logger.info("Worker started, polling for jobs...")
    while True:
        db = SessionLocal()
        try:
            job = (
                db.query(ScrapeJob)
                .filter(ScrapeJob.status == "pending")
                .order_by(ScrapeJob.created_at.asc())
                .first()
            )
            if job:
                logger.info(f"Processing job {job.id}")
                await process_job(job.id, db)
            else:
                await asyncio.sleep(5)
        except Exception as e:
            logger.error(f"Worker error: {e}")
            await asyncio.sleep(5)
        finally:
            db.close()


def run_worker():
    asyncio.run(poll_jobs())


if __name__ == "__main__":
    run_worker()
