"""Celery application factory."""

from celery import Celery


def create_celery_app(
    name: str,
    broker_url: str,
    result_backend: str,
    timezone: str = "Asia/Shanghai",
) -> Celery:
    app = Celery(name, broker=broker_url, backend=result_backend)
    app.conf.update(
        task_track_started=True,
        timezone=timezone,
        enable_utc=False,
        worker_prefetch_multiplier=1,
        worker_hijack_root_logger=False,
        broker_connection_retry_on_startup=True,
    )
    return app
