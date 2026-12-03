from serviceloom.services.worker.tasks import celery_app, digest_weekly


def test_beat_schedule_contains_jobs():
    schedule = celery_app.conf.beat_schedule
    assert "digest-weekly" in schedule
    assert "digest-monthly" in schedule
    assert "cleanup-uploads" in schedule


def test_task_names_are_stable():
    assert digest_weekly.name == "serviceloom.digest.weekly"
