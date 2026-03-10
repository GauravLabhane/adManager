from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger


def token_refresh_job() -> None:
    """Refresh Meta tokens expiring within 10 days."""
    from app.db.session import SessionLocal
    from app.db.models import MetaAuthorization
    from datetime import datetime, timezone, timedelta
    from app.services.meta_oauth import get_long_lived_token
    db = SessionLocal()
    try:
        threshold = datetime.now(timezone.utc) + timedelta(days=10)
        rows = db.query(MetaAuthorization).filter(MetaAuthorization.token_expiry <= threshold).all()
        for row in rows:
            try:
                long_lived = get_long_lived_token(row.access_token)
                row.access_token = long_lived["access_token"]
                exp = long_lived.get("expires_in")
                row.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=exp) if exp else datetime.now(timezone.utc) + timedelta(days=60)
            except Exception:
                continue
        db.commit()
    finally:
        db.close()


def insights_sync_job() -> None:
    """Fetch insights from Meta for all ad accounts and upsert into ad_insights."""
    from app.db.session import SessionLocal
    from app.db.models import MetaAuthorization, Client, AdInsight
    from app.services.meta_marketing import get_partner_token
    # TODO: call Meta Insights API per ad account and upsert AdInsight
    # Placeholder: no-op until meta_marketing has get_insights()
    db = SessionLocal()
    try:
        token = get_partner_token(db)
        if not token:
            return
        # For each client with ad_account_id, fetch insights and upsert
        clients = db.query(Client).filter(Client.ad_account_id.isnot(None)).all()
        for client in clients:
            pass  # TODO: Meta Insights API
        db.commit()
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler()
    scheduler.add_job(token_refresh_job, CronTrigger(hour=2, minute=0), id="token_refresh")
    scheduler.add_job(insights_sync_job, "interval", minutes=30, id="insights_sync")
    scheduler.start()
    return scheduler
