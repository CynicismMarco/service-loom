"""Dependency wiring for the digest service."""

from serviceloom.core.config import Settings
from serviceloom.core.llm import OpenAICompatibleClient
from serviceloom.core.notifier import SmtpNotifier
from serviceloom.core.repository import MongoDocumentRepository
from serviceloom.core.storage import MinioStorage
from serviceloom.services.digest.pipeline import DigestPipeline


def build_digest_service(settings: Settings) -> DigestPipeline:
    storage = MinioStorage(
        endpoint=settings.storage_endpoint,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        bucket=settings.storage_bucket,
        secure=settings.storage_secure,
    )
    repository = MongoDocumentRepository(
        uri=settings.mongo_uri,
        database=settings.mongo_database,
        collection=settings.mongo_collection,
    )
    llm = OpenAICompatibleClient(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout,
        max_retries=settings.llm_max_retries,
    )
    notifier = SmtpNotifier(
        host=settings.smtp_host,
        port=settings.smtp_port,
        sender=settings.smtp_sender,
        username=settings.smtp_username,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        use_ssl=settings.smtp_use_ssl,
    )
    return DigestPipeline(
        repository=repository,
        storage=storage,
        llm=llm,
        notifier=notifier,
        max_content_chars=settings.digest_max_content_chars,
    )
