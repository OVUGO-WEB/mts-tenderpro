"""
MTS TenderPro Background Worker
Runs scheduled jobs:
  - Discovery fetch: every 6 hours
  - AI matching: after each discovery run
  - Notification dispatch: after matching
"""
import logging
import os
import time
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from ..database import SessionLocal
from ..models.discovery import DiscoveryLog, DiscoverySource
from ..services import discovery_provider as dp
from ..services.tender_matching import run_matching
from ..services.notification_service import create_discovery_notifications
from ..models.user import User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("worker")


def run_discovery_job():
    """Fetch all sources, run matching, create notifications."""
    logger.info(f"Discovery job started at {datetime.now(timezone.utc).isoformat()}")
    db = SessionLocal()
    start = time.time()
    total_found = 0
    total_new = 0
    total_matched = 0
    total_notifications = 0
    errors: list[str] = []

    try:
        # Ensure sources are seeded
        dp.seed_sources(db)

        # Fetch all active sources
        sources = db.query(DiscoverySource).filter(DiscoverySource.is_active == True).all()  # noqa: E712
        logger.info(f"Running discovery for {len(sources)} sources...")

        all_discovered = []
        for source in sources:
            try:
                result = dp.run_source(db, source, timeout=30)
                found = result.get("items_found", 0)
                new = result.get("items_new", 0)
                total_found += found
                total_new += new
                logger.info(f"  {source.name}: {found} found, {new} new")
            except Exception as e:
                errors.append(f"{source.name}: {str(e)[:200]}")
                logger.error(f"  {source.name}: ERROR - {e}")

        # Run AI matching for all users
        users = db.query(User).all()
        for user in users:
            try:
                matches = run_matching(db, user)
                if matches:
                    matched_count = len([m for m in matches if m.get("score", 0) >= 0.4])
                    total_matched += matched_count
                    # Create notifications for high-match tenders
                    notif_count = create_discovery_notifications(db, user.id, matches)
                    total_notifications += notif_count
                    if matched_count:
                        logger.info(f"  User {user.email}: {matched_count} matches, {notif_count} notifications")
            except Exception as e:
                logger.error(f"  Matching for {user.email}: {e}")

        duration = time.time() - start
        log = DiscoveryLog(
            items_found=total_found,
            items_new=total_new,
            items_matched=total_matched,
            notifications_sent=total_notifications,
            status="OK" if not errors else "PARTIAL",
            errors_json=str(errors) if errors else None,
            duration_seconds=round(duration, 3),
        )
        db.add(log)
        db.commit()

        logger.info(
            f"Discovery job complete: {total_found} found, {total_new} new, "
            f"{total_matched} matched, {total_notifications} notifications in {duration:.1f}s"
        )
    except Exception as e:
        logger.error(f"Discovery job failed: {e}")
        try:
            log = DiscoveryLog(
                items_found=total_found,
                items_new=total_new,
                status="ERROR",
                errors_json=str(e)[:500],
                duration_seconds=round(time.time() - start, 3),
            )
            db.add(log)
            db.commit()
        except Exception:
            pass
    finally:
        db.close()


def run_manual_fetch(source_id: str | None = None):
    """Manually trigger a fetch (used by API endpoints)."""
    db = SessionLocal()
    try:
        dp.seed_sources(db)
        if source_id:
            source = db.query(DiscoverySource).filter(DiscoverySource.id == source_id).first()
            if source:
                dp.run_source(db, source, timeout=30)
        else:
            sources = db.query(DiscoverySource).filter(DiscoverySource.is_active == True).all()  # noqa: E712
            for source in sources:
                try:
                    dp.run_source(db, source, timeout=30)
                except Exception as e:
                    logger.error(f"Manual fetch {source.name}: {e}")

        # Run matching + notifications
        users = db.query(User).all()
        for user in users:
            try:
                matches = run_matching(db, user)
                create_discovery_notifications(db, user.id, matches)
            except Exception as e:
                logger.error(f"Manual matching {user.email}: {e}")
    finally:
        db.close()


def main():
    """Start the scheduler."""
    logger.info("=" * 60)
    logger.info("MTS TenderPro Background Worker")
    logger.info("=" * 60)

    scheduler = BlockingScheduler()

    # Discovery job: every 6 hours
    scheduler.add_job(
        run_discovery_job,
        trigger=IntervalTrigger(hours=6),
        id="discovery_fetch",
        name="Discovery Fetch + Match + Notify",
        max_instances=1,
        coalesce=True,
    )

    logger.info("Scheduled: discovery_fetch every 6 hours")

    # Run once on startup (after 10s delay to let DB settle)
    logger.info("Running initial discovery in 10 seconds...")
    scheduler.add_job(
        run_discovery_job,
        trigger="date",
        id="initial_fetch",
        run_date=datetime.now(timezone.utc).replace(second=0, microsecond=0),
    )

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Worker shutdown")


if __name__ == "__main__":
    main()
