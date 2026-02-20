"""
Bulk re-enrichment script.
Processes all businesses with enrichment_status='pending' (or 'failed')
using the improved enricher (OSM-first + website crawl).

Usage:
    python3 -m app.scraper.reenrich
    python3 -m app.scraper.reenrich --failed   # also retry failed ones
    python3 -m app.scraper.reenrich --limit 100
"""
import asyncio
import argparse
import logging
import time

from app.database import SessionLocal
from app.models.business import Business
from app.models.contact import Contact
from app.models.social_profile import SocialProfile
from app.scraper.enricher import enrich_business

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 20  # concurrent enrichments per batch
VALID_PLATFORMS = {"instagram", "facebook", "linkedin", "google_business"}


async def reenrich_batch(businesses, db):
    tasks = []
    for b in businesses:
        tasks.append(enrich_business(
            website=b.website,
            osm_phone=b.phone,
            osm_email=None,
        ))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    success = partial = failed = 0
    for b, result in zip(businesses, results):
        if isinstance(result, Exception):
            logger.warning(f"[REENRICH] Exception for {b.name}: {result}")
            b.enrichment_status = "failed"
            db.commit()
            failed += 1
            continue

        try:
            # Remove old contacts and social profiles
            db.query(Contact).filter(Contact.business_id == b.id).delete()
            db.query(SocialProfile).filter(SocialProfile.business_id == b.id).delete()
            db.flush()

            for c in result.get("contacts", []):
                db.add(Contact(
                    business_id=b.id,
                    name=c.get("name"),
                    role=c.get("role"),
                    email=c.get("email"),
                    phone=c.get("phone"),
                    is_primary=True,
                ))

            for sp in result.get("social_profiles", []):
                if sp["platform"] in VALID_PLATFORMS:
                    db.add(SocialProfile(
                        business_id=b.id,
                        platform=sp["platform"],
                        url=sp["url"],
                    ))

            b.enrichment_status = result.get("status", "failed")
            db.commit()
        except Exception as e:
            logger.warning(f"[REENRICH] DB error for {b.name}: {e}")
            db.rollback()
            failed += 1
            continue

        if b.enrichment_status == "success":
            success += 1
        elif b.enrichment_status == "partial":
            partial += 1
        else:
            failed += 1

    return success, partial, failed


async def run(include_failed: bool = False, limit: int = 0):
    db = SessionLocal()
    try:
        statuses = ["pending"]
        if include_failed:
            statuses.append("failed")

        query = db.query(Business).filter(Business.enrichment_status.in_(statuses))
        if limit:
            query = query.limit(limit)
        businesses = query.all()

        total = len(businesses)
        logger.info(f"[REENRICH] Found {total} businesses to re-enrich (statuses: {statuses})")

        total_success = total_partial = total_failed = 0
        start = time.time()

        for i in range(0, total, BATCH_SIZE):
            batch = businesses[i:i + BATCH_SIZE]
            logger.info(f"[REENRICH] Batch {i // BATCH_SIZE + 1}: processing {len(batch)} businesses...")
            s, p, f = await reenrich_batch(batch, db)
            total_success += s
            total_partial += p
            total_failed += f
            done = i + len(batch)
            elapsed = time.time() - start
            rate = done / elapsed if elapsed > 0 else 0
            logger.info(
                f"[REENRICH] Progress: {done}/{total} | "
                f"success={total_success} partial={total_partial} failed={total_failed} | "
                f"{rate:.1f}/s"
            )

        elapsed = time.time() - start
        logger.info(
            f"[REENRICH] === Done in {elapsed:.0f}s ===\n"
            f"  Success:  {total_success} ({100*total_success//total if total else 0}%)\n"
            f"  Partial:  {total_partial} ({100*total_partial//total if total else 0}%)\n"
            f"  Failed:   {total_failed} ({100*total_failed//total if total else 0}%)\n"
            f"  Total:    {total}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--failed", action="store_true", help="Also retry failed businesses")
    parser.add_argument("--limit", type=int, default=0, help="Max businesses to process (0 = all)")
    args = parser.parse_args()
    asyncio.run(run(include_failed=args.failed, limit=args.limit))
