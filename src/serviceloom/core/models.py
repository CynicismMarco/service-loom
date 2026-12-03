"""Shared data models."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field


def ensure_utc(value: datetime) -> datetime:
    """Attach UTC to naive datetimes so comparisons stay consistent."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class Document(BaseModel):
    """A source document stored in object storage."""

    id: str
    title: str
    content_key: str
    created_at: datetime
    abstract: str | None = None
    guide: str | None = None


class DigestItem(BaseModel):
    document_id: str
    title: str
    abstract: str
    guide: str


class DigestFailure(BaseModel):
    document_id: str
    title: str
    error: str


class DigestRunResult(BaseModel):
    since: datetime
    until: datetime
    processed: int
    skipped: int
    failed: int
    sent: bool
    recipients: list[str] = Field(default_factory=list)
    items: list[DigestItem] = Field(default_factory=list)
    failures: list[DigestFailure] = Field(default_factory=list)
    html: str | None = None


class LogChunk(BaseModel):
    content: str
    next_offset: int
    file_size: int
    truncated: bool


class UploadSession(BaseModel):
    upload_id: str
    filename: str
    total_chunks: int
    created_at: datetime


class JobResult(BaseModel):
    job: str
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int
