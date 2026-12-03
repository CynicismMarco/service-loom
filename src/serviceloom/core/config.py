"""Application settings loaded from environment variables and .env files."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Every field can be overridden with a ``SERVICELOOM_`` prefixed environment
    variable, for example ``SERVICELOOM_STORAGE_ENDPOINT``.
    """

    model_config = SettingsConfigDict(
        env_prefix="SERVICELOOM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    log_level: str = "INFO"

    # Object storage
    storage_endpoint: str = "localhost:9000"
    storage_access_key: str = "minioadmin"
    storage_secret_key: str = "minioadmin"
    storage_secure: bool = False
    storage_bucket: str = "service-loom"

    # MongoDB
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_database: str = "service_loom"
    mongo_collection: str = "documents"

    # OpenAI compatible LLM endpoint
    llm_base_url: str = "http://localhost:8000/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen2.5-7b-instruct"
    llm_timeout: float = Field(default=120.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)

    # Digest pipeline
    digest_max_content_chars: int = Field(default=60_000, gt=0)
    digest_recipients: str = ""

    # SMTP
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=25, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    smtp_use_ssl: bool = False
    smtp_sender: str = "noreply@example.com"

    # Relay service
    relay_workspace: Path = Path("data/relay")
    relay_api_key: str = ""
    relay_jobs_file: Path = Path("config/jobs.json")
    max_upload_bytes: int = Field(default=512 * 1024 * 1024, gt=0)
    log_chunk_bytes: int = Field(default=64 * 1024, gt=0)

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    @property
    def recipient_list(self) -> list[str]:
        return [item.strip() for item in self.digest_recipients.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
