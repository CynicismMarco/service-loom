"""FastAPI application for the file relay service."""

import secrets

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from serviceloom import __version__
from serviceloom.core.config import Settings, get_settings
from serviceloom.core.errors import (
    JobExecutionError,
    JobNotFoundError,
    JobParameterError,
    PathViolationError,
    UploadChunkError,
    UploadIncompleteError,
    UploadNotFoundError,
    UploadTooLargeError,
)
from serviceloom.core.logging import configure_logging
from serviceloom.services.relay.chunk_store import ChunkStore
from serviceloom.services.relay.jobs import JobRegistry
from serviceloom.services.relay.log_reader import tail_file
from serviceloom.services.relay.paths import resolve_within


class UploadInitRequest(BaseModel):
    filename: str
    total_chunks: int = Field(ge=1, le=10_000)


class TailRequest(BaseModel):
    path: str
    offset: int = 0
    max_bytes: int | None = Field(default=None, ge=1)


class JobRunRequest(BaseModel):
    params: dict[str, str] = Field(default_factory=dict)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    root = settings.relay_workspace.resolve()
    chunk_store = ChunkStore(root, max_upload_bytes=settings.max_upload_bytes)
    job_registry = JobRegistry.from_file(settings.relay_jobs_file, root)

    app = FastAPI(
        title="ServiceLoom Relay",
        version=__version__,
        description="Chunked file transfer, incremental log reading, and allowlisted jobs.",
    )
    app.state.settings = settings
    app.state.chunk_store = chunk_store
    app.state.job_registry = job_registry

    def require_api_key(request: Request) -> None:
        if not settings.relay_api_key:
            return
        provided = request.headers.get("x-api-key", "")
        if not secrets.compare_digest(provided, settings.relay_api_key):
            raise HTTPException(status_code=401, detail="invalid or missing api key")

    auth = [Depends(require_api_key)]

    @app.exception_handler(PathViolationError)
    async def handle_path_error(_: Request, exc: PathViolationError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(UploadNotFoundError)
    async def handle_upload_missing(_: Request, exc: UploadNotFoundError):
        return JSONResponse(status_code=404, content={"detail": f"上传会话不存在: {exc}"})

    @app.exception_handler(UploadChunkError)
    async def handle_chunk_error(_: Request, exc: UploadChunkError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(UploadIncompleteError)
    async def handle_upload_incomplete(_: Request, exc: UploadIncompleteError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(UploadTooLargeError)
    async def handle_upload_too_large(_: Request, exc: UploadTooLargeError):
        return JSONResponse(status_code=413, content={"detail": str(exc)})

    @app.exception_handler(JobNotFoundError)
    async def handle_job_missing(_: Request, exc: JobNotFoundError):
        return JSONResponse(status_code=404, content={"detail": f"任务不存在: {exc}"})

    @app.exception_handler(JobParameterError)
    async def handle_job_parameter_error(_: Request, exc: JobParameterError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(JobExecutionError)
    async def handle_job_execution_error(_: Request, exc: JobExecutionError):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(FileExistsError)
    async def handle_file_exists(_: Request, exc: FileExistsError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def handle_file_missing(_: Request, exc: FileNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "relay", "version": __version__}

    @app.get("/jobs", dependencies=auth)
    def list_jobs(request: Request) -> dict:
        return {"jobs": request.app.state.job_registry.list_jobs()}

    @app.post("/jobs/{name}/run", dependencies=auth)
    def run_job(name: str, payload: JobRunRequest, request: Request):
        return request.app.state.job_registry.run(name, payload.params)

    @app.post("/uploads", status_code=201, dependencies=auth)
    def init_upload(payload: UploadInitRequest, request: Request):
        return request.app.state.chunk_store.init_upload(payload.filename, payload.total_chunks)

    @app.put("/uploads/{upload_id}/chunks/{index}", dependencies=auth)
    async def upload_chunk(upload_id: str, index: int, request: Request):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                declared_size = int(content_length)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Content-Length 无效") from exc
            if declared_size > settings.max_upload_bytes:
                raise HTTPException(status_code=413, detail="分片超过大小限制")

        data = await request.body()
        received = request.app.state.chunk_store.write_chunk(upload_id, index, data)
        return {"upload_id": upload_id, "index": index, "received_bytes": received}

    @app.post("/uploads/{upload_id}/complete", dependencies=auth)
    def complete_upload(upload_id: str, request: Request):
        destination = request.app.state.chunk_store.complete(upload_id)
        return {
            "path": destination.relative_to(root).as_posix(),
            "size": destination.stat().st_size,
        }

    @app.get("/files", dependencies=auth)
    def download_file(path: str, request: Request):
        target = resolve_within(root, path)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="文件不存在")
        return FileResponse(target)

    @app.post("/logs/tail", dependencies=auth)
    def read_log(payload: TailRequest, request: Request):
        max_bytes = min(payload.max_bytes or settings.log_chunk_bytes, settings.log_chunk_bytes)
        return tail_file(root, payload.path, payload.offset, max_bytes)

    return app


app = create_app()
