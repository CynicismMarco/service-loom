from serviceloom.core.config import Settings


def test_defaults(monkeypatch):
    monkeypatch.delenv("SERVICELOOM_LOG_LEVEL", raising=False)
    monkeypatch.delenv("SERVICELOOM_STORAGE_BUCKET", raising=False)
    settings = Settings(_env_file=None)
    assert settings.storage_bucket == "service-loom"
    assert settings.log_level == "INFO"
    assert settings.recipient_list == []


def test_environment_override(monkeypatch):
    monkeypatch.setenv("SERVICELOOM_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("SERVICELOOM_DIGEST_RECIPIENTS", "a@example.com, b@example.com")
    settings = Settings(_env_file=None)
    assert settings.log_level == "DEBUG"
    assert settings.recipient_list == ["a@example.com", "b@example.com"]
