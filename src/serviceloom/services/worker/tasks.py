"""Celery worker and scheduled jobs for ServiceLoom."""

import logging
from datetime import datetime, timedelta, timezone

from celery.schedules import crontab

from serviceloom.core.config import get_settings
from serviceloom.core.logging import configure_logging
from serviceloom.core.tasks import create_celery_app
from serviceloom.services.digest.factory import build_digest_service
from serviceloom.services.relay.chunk_store import ChunkStore

logger = logging.getLogger(__name__)

_settings = get_settings()
celery_app = create_celery_app(
    "service_loom",
    broker_url=_settings.celery_broker_url,
    result_backend=_settings.celery_result_backend,
)
celery_app.conf.beat_schedule = {
    "digest-weekly": {
        "task": "serviceloom.digest.weekly",
        "schedule": crontab(day_of_week="mon", hour=8, minute=0),
    },
    "digest-monthly": {
        "task": "serviceloom.digest.monthly",
        "schedule": crontab(day_of_month="1", hour=8, minute=15),
    },
    "cleanup-uploads": {
        "task": "serviceloom.relay.cleanup_uploads",
        "schedule": crontab(hour=3, minute=0),
    },
}


def _run_digest(days: int) -> dict:
    settings = get_settings()
    configure_logging(settings.log_level)
    if not settings.recipient_list:
        logger.warning("SERVICELOOM_DIGEST_RECIPIENTS is empty; digest will not be sent")

    service = build_digest_service(settings)
    now = datetime.now(timezone.utc)
    result = service.run(now - timedelta(days=days), now, settings.recipient_list)
    return result.model_dump(mode="json")


@celery_app.task(name="serviceloom.digest.weekly")
def digest_weekly() -> dict:
    return _run_digest(days=7)


@celery_app.task(name="serviceloom.digest.monthly")
def digest_monthly() -> dict:
    return _run_digest(days=30)


@celery_app.task(name="serviceloom.relay.cleanup_uploads")
def cleanup_uploads(max_age_hours: int = 24) -> dict:
    settings = get_settings()
    store = ChunkStore(settings.relay_workspace, settings.max_upload_bytes)
    return {"removed": store.cleanup_stale(max_age_hours=max_age_hours)}
