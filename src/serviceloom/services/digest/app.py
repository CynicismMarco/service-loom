"""FastAPI application for the digest service."""

from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from serviceloom import __version__
from serviceloom.core.config import Settings, get_settings
from serviceloom.core.logging import configure_logging
from serviceloom.core.models import ensure_utc
from serviceloom.services.digest.factory import build_digest_service
from serviceloom.services.digest.pipeline import DigestPipeline


class DigestRequest(BaseModel):
    since: datetime | None = None
    until: datetime | None = None
    recipients: list[str] | None = None
    dry_run: bool = False


def get_digest_service(request: Request) -> DigestPipeline:
    service = getattr(request.app.state, "digest_service", None)
    if service is None:
        service = build_digest_service(request.app.state.settings)
        request.app.state.digest_service = service
    return service


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="ServiceLoom Digest",
        version=__version__,
        description="Read documents from object storage, generate digests with an LLM, and send an email report.",
    )
    app.state.settings = settings

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "digest", "version": __version__}

    @app.post("/digest/run")
    def run_digest(
        payload: DigestRequest,
        service: DigestPipeline = Depends(get_digest_service),  # noqa: B008
    ):
        now = datetime.now(timezone.utc)
        since = ensure_utc(payload.since or (now - timedelta(days=7)))
        until = ensure_utc(payload.until or now)
        if since >= until:
            raise HTTPException(status_code=400, detail="since 必须早于 until")

        recipients = payload.recipients
        if recipients is None:
            recipients = settings.recipient_list
        recipients = [item.strip() for item in recipients if item.strip()]
        if any("@" not in item for item in recipients):
            raise HTTPException(status_code=400, detail="收件人邮箱格式不正确")
        if not recipients and not payload.dry_run:
            raise HTTPException(
                status_code=400,
                detail="未配置收件人，请传入 recipients 或设置 SERVICELOOM_DIGEST_RECIPIENTS",
            )

        result = service.run(since, until, recipients, dry_run=payload.dry_run)
        if not payload.dry_run:
            return result.model_copy(update={"html": None})
        return result

    return app


app = create_app()
