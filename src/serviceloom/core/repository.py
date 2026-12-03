"""Document repository abstraction with a MongoDB implementation."""

from datetime import datetime, timezone
from typing import Protocol

from bson import ObjectId
from pymongo import MongoClient

from serviceloom.core.errors import DocumentNotFoundError
from serviceloom.core.models import Document


class DocumentRepository(Protocol):
    def list_documents(self, since: datetime, until: datetime) -> list[Document]:
        ...

    def save_digest(self, document_id: str, abstract: str, guide: str) -> None:
        ...


class MongoDocumentRepository:
    """Reads documents and stores generated digests in MongoDB.

    Expected document shape::

        {
            "_id": ObjectId,
            "title": str,
            "content_key": str,
            "created_at": datetime,
            "deleted": bool,
            "abstract": str,
            "guide": str
        }
    """

    def __init__(
        self,
        uri: str,
        database: str,
        collection: str,
        client: MongoClient | None = None,
    ) -> None:
        self._client = client or MongoClient(uri, tz_aware=True)
        self._collection = self._client[database][collection]

    def list_documents(self, since: datetime, until: datetime) -> list[Document]:
        query = {
            "created_at": {"$gte": since, "$lte": until},
            "deleted": {"$ne": True},
        }
        cursor = self._collection.find(query).sort("created_at", 1)
        return [self._to_document(item) for item in cursor]

    def save_digest(self, document_id: str, abstract: str, guide: str) -> None:
        try:
            object_id = ObjectId(document_id)
        except Exception as exc:  # bson raises several exception types
            raise DocumentNotFoundError(f"invalid document id: {document_id}") from exc

        result = self._collection.update_one(
            {"_id": object_id},
            {
                "$set": {
                    "abstract": abstract,
                    "guide": guide,
                    "digested_at": datetime.now(timezone.utc),
                }
            },
        )
        if result.matched_count == 0:
            raise DocumentNotFoundError(document_id)

    @staticmethod
    def _to_document(item: dict) -> Document:
        created_at = item["created_at"]
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return Document(
            id=str(item["_id"]),
            title=item.get("title", ""),
            content_key=item["content_key"],
            created_at=created_at,
            abstract=item.get("abstract"),
            guide=item.get("guide"),
        )
