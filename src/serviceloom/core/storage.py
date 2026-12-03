"""Object storage abstraction with a MinIO implementation."""

from io import BytesIO
from typing import Protocol

from minio import Minio


class ObjectStorage(Protocol):
    def ensure_bucket(self) -> None:
        ...

    def upload_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        ...

    def download_bytes(self, key: str) -> bytes:
        ...

    def delete(self, key: str) -> None:
        ...

    def list_keys(self, prefix: str = "") -> list[str]:
        ...

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str:
        ...


class MinioStorage:
    """Small wrapper around the MinIO client used by the examples."""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ) -> None:
        self._client = Minio(
            endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )
        self._bucket = bucket
        self._bucket_ready = False

    def ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)
        self._bucket_ready = True

    def upload_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self.ensure_bucket()
        self._client.put_object(
            self._bucket,
            key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return key

    def download_bytes(self, key: str) -> bytes:
        response = self._client.get_object(self._bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def delete(self, key: str) -> None:
        self._client.remove_object(self._bucket, key)

    def list_keys(self, prefix: str = "") -> list[str]:
        return [
            item.object_name
            for item in self._client.list_objects(self._bucket, prefix=prefix, recursive=True)
        ]

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str:
        return self._client.presigned_get_object(self._bucket, key, expires=expires_seconds)
