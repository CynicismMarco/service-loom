from datetime import datetime, timezone

import pytest

from serviceloom.core.errors import DigestFormatError
from serviceloom.core.models import Document
from serviceloom.services.digest.parser import parse_digest
from serviceloom.services.digest.pipeline import DigestPipeline

SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 1, 8, tzinfo=timezone.utc)


class FakeRepository:
    def __init__(self, documents):
        self.documents = documents
        self.saved = {}

    def list_documents(self, since, until):
        return self.documents

    def save_digest(self, document_id, abstract, guide):
        self.saved[document_id] = (abstract, guide)


class FakeStorage:
    def __init__(self, objects):
        self.objects = objects

    def download_bytes(self, key):
        return self.objects[key]


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete(self, system_prompt, user_prompt):
        self.calls.append((system_prompt, user_prompt))
        return self.answer


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send_html(self, subject, recipients, html):
        self.sent.append((subject, recipients, html))


def make_document(document_id, abstract=None, guide=None):
    return Document(
        id=document_id,
        title=f"文档 {document_id}",
        content_key=f"docs/{document_id}.md",
        created_at=SINCE,
        abstract=abstract,
        guide=guide,
    )


def test_parse_digest():
    abstract, guide = parse_digest("# 摘要\n这是摘要。\n\n# 导读\n1. 方法\n2. 结论\n")
    assert abstract == "这是摘要。"
    assert guide.startswith("1. 方法")


def test_parse_digest_rejects_incomplete_output():
    with pytest.raises(DigestFormatError):
        parse_digest("只有一段普通文本")


def test_pipeline_generates_digest_and_sends_mail():
    document = make_document("1")
    repository = FakeRepository([document])
    storage = FakeStorage({document.content_key: "# 正文\n内容".encode()})
    llm = FakeLLM("# 摘要\n这是摘要。\n\n# 导读\n1. 方法\n2. 结论")
    notifier = FakeNotifier()

    pipeline = DigestPipeline(repository, storage, llm, notifier)
    result = pipeline.run(SINCE, UNTIL, ["reader@example.com"])

    assert result.processed == 1
    assert result.failed == 0
    assert result.sent is True
    assert repository.saved["1"] == ("这是摘要。", "1. 方法\n2. 结论")
    assert len(notifier.sent) == 1
    assert notifier.sent[0][1] == ["reader@example.com"]
    assert "这是摘要。" in notifier.sent[0][2]


def test_pipeline_skips_documents_with_existing_digest():
    document = make_document("2", abstract="已有摘要", guide="已有导读")
    notifier = FakeNotifier()
    pipeline = DigestPipeline(
        FakeRepository([document]),
        FakeStorage({}),
        FakeLLM(""),
        notifier,
    )

    result = pipeline.run(SINCE, UNTIL, ["reader@example.com"])

    assert result.processed == 0
    assert result.skipped == 1
    assert result.sent is False
    assert notifier.sent == []


def test_pipeline_records_failures_without_stopping():
    document = make_document("3")
    notifier = FakeNotifier()
    pipeline = DigestPipeline(
        FakeRepository([document]),
        FakeStorage({document.content_key: b"content"}),
        FakeLLM("模型输出格式错误"),
        notifier,
    )

    result = pipeline.run(SINCE, UNTIL, ["reader@example.com"])

    assert result.processed == 0
    assert result.failed == 1
    assert result.failures[0].document_id == "3"
    assert result.sent is True


def test_pipeline_survives_notifier_failure():
    class BrokenNotifier:
        def send_html(self, subject, recipients, html):
            raise RuntimeError("smtp unavailable")

    document = make_document("4")
    repository = FakeRepository([document])
    pipeline = DigestPipeline(
        repository,
        FakeStorage({document.content_key: b"content"}),
        FakeLLM("# 摘要\n摘要\n\n# 导读\n1. 导读"),
        BrokenNotifier(),
    )

    result = pipeline.run(SINCE, UNTIL, ["reader@example.com"])

    assert result.processed == 1
    assert result.sent is False
    assert repository.saved["4"] == ("摘要", "1. 导读")
