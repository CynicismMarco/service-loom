"""Digest pipeline: read documents, ask the model, store and mail the result."""

import logging
from datetime import datetime

from serviceloom.core.models import (
    DigestFailure,
    DigestItem,
    DigestRunResult,
    Document,
    ensure_utc,
)
from serviceloom.services.digest.parser import parse_digest
from serviceloom.services.digest.prompts import SYSTEM_PROMPT, build_user_prompt
from serviceloom.services.digest.render import render_digest_email

logger = logging.getLogger(__name__)


class DigestPipeline:
    def __init__(
        self,
        repository,
        storage,
        llm,
        notifier,
        max_content_chars: int = 60_000,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._llm = llm
        self._notifier = notifier
        self._max_content_chars = max_content_chars

    def run(
        self,
        since: datetime,
        until: datetime,
        recipients: list[str],
        dry_run: bool = False,
    ) -> DigestRunResult:
        since = ensure_utc(since)
        until = ensure_utc(until)

        documents = self._repository.list_documents(since, until)
        items: list[DigestItem] = []
        failures: list[DigestFailure] = []
        skipped = 0

        for document in documents:
            if document.abstract and document.guide:
                skipped += 1
                continue
            try:
                item = self._process(document)
            except Exception as exc:
                logger.exception("failed to digest document %s", document.id)
                failures.append(
                    DigestFailure(
                        document_id=document.id,
                        title=document.title,
                        error=str(exc),
                    )
                )
            else:
                items.append(item)

        html = render_digest_email(since, until, items, failures)
        sent = False
        if recipients and not dry_run and (items or failures):
            subject = f"文档摘要简报 {since:%Y-%m-%d} ~ {until:%Y-%m-%d}"
            try:
                self._notifier.send_html(subject, recipients, html)
                sent = True
            except Exception as exc:  # noqa: BLE001 - 通知器可替换，异常类型不可枚举
                logger.warning("摘要简报发送失败，结果仍然保留: %s", exc)

        return DigestRunResult(
            since=since,
            until=until,
            processed=len(items),
            skipped=skipped,
            failed=len(failures),
            sent=sent,
            recipients=recipients,
            items=items,
            failures=failures,
            html=html,
        )

    def _process(self, document: Document) -> DigestItem:
        content = self._storage.download_bytes(document.content_key).decode(
            "utf-8", errors="replace"
        )
        if len(content) > self._max_content_chars:
            content = content[: self._max_content_chars] + "\n\n[内容已截断]"

        answer = self._llm.complete(
            SYSTEM_PROMPT,
            build_user_prompt(document.title, content),
        )
        abstract, guide = parse_digest(answer)
        self._repository.save_digest(document.id, abstract, guide)
        return DigestItem(
            document_id=document.id,
            title=document.title,
            abstract=abstract,
            guide=guide,
        )
