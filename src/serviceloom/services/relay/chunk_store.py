"""Chunked upload sessions stored on the local filesystem."""

import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from serviceloom.core.errors import (
    PathViolationError,
    UploadChunkError,
    UploadIncompleteError,
    UploadNotFoundError,
    UploadTooLargeError,
)
from serviceloom.core.models import UploadSession


class ChunkStore:
    """Stores upload chunks in ``<root>/.uploads`` and merged files in ``<root>/files``."""

    def __init__(self, root: Path, max_upload_bytes: int = 512 * 1024 * 1024) -> None:
        self._root = root.resolve()
        self._uploads_dir = self._root / ".uploads"
        self._files_dir = self._root / "files"
        self._max_upload_bytes = max_upload_bytes
        self._uploads_dir.mkdir(parents=True, exist_ok=True)
        self._files_dir.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def init_upload(self, filename: str, total_chunks: int) -> UploadSession:
        self._validate_filename(filename)
        if total_chunks < 1 or total_chunks > 10_000:
            raise UploadChunkError("total_chunks 必须在 1 到 10000 之间")

        session = UploadSession(
            upload_id=uuid.uuid4().hex,
            filename=filename,
            total_chunks=total_chunks,
            created_at=datetime.now(timezone.utc),
        )
        session_dir = self._session_dir(session.upload_id)
        session_dir.mkdir(parents=True, exist_ok=False)
        self._session_file(session.upload_id).write_text(
            session.model_dump_json(), encoding="utf-8"
        )
        return session

    def write_chunk(self, upload_id: str, index: int, data: bytes) -> int:
        session = self._load(upload_id)
        if index < 0 or index >= session.total_chunks:
            raise UploadChunkError(f"分片序号越界: {index}")
        if not data:
            raise UploadChunkError("分片内容为空")

        session_dir = self._session_dir(upload_id)
        chunk_path = session_dir / f"chunk_{index:05d}"
        existing = sum(
            item.stat().st_size for item in session_dir.glob("chunk_*") if item.is_file()
        )
        if chunk_path.exists():
            existing -= chunk_path.stat().st_size
        if existing + len(data) > self._max_upload_bytes:
            raise UploadTooLargeError("上传内容超过大小限制")

        chunk_path.write_bytes(data)
        return len(data)

    def complete(self, upload_id: str) -> Path:
        session = self._load(upload_id)
        self._validate_filename(session.filename)
        session_dir = self._session_dir(upload_id)
        missing = [
            index
            for index in range(session.total_chunks)
            if not (session_dir / f"chunk_{index:05d}").is_file()
        ]
        if missing:
            raise UploadIncompleteError(f"缺少分片: {missing[:10]}")

        destination = self._files_dir / session.filename
        if destination.exists():
            raise FileExistsError(f"目标文件已存在: {session.filename}")

        with destination.open("wb") as output:
            for index in range(session.total_chunks):
                output.write((session_dir / f"chunk_{index:05d}").read_bytes())

        shutil.rmtree(session_dir)
        return destination

    def cleanup_stale(self, max_age_hours: int = 24) -> int:
        if not self._uploads_dir.exists():
            return 0

        cutoff = time.time() - max_age_hours * 3600
        removed = 0
        for entry in self._uploads_dir.iterdir():
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1
        return removed

    def _load(self, upload_id: str) -> UploadSession:
        if not upload_id or not upload_id.isalnum():
            raise UploadNotFoundError(upload_id)
        path = self._session_file(upload_id)
        if not path.is_file():
            raise UploadNotFoundError(upload_id)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise UploadNotFoundError(upload_id) from exc
        return UploadSession.model_validate(payload)

    def _session_dir(self, upload_id: str) -> Path:
        return self._uploads_dir / upload_id

    def _session_file(self, upload_id: str) -> Path:
        return self._session_dir(upload_id) / "session.json"

    @staticmethod
    def _validate_filename(filename: str) -> None:
        if (
            not filename
            or filename in {".", ".."}
            or filename != Path(filename).name
            or "/" in filename
            or "\\" in filename
        ):
            raise PathViolationError(f"非法文件名: {filename}")
