import pytest

from serviceloom.core.errors import (
    PathViolationError,
    UploadIncompleteError,
    UploadNotFoundError,
)
from serviceloom.services.relay.chunk_store import ChunkStore


def test_upload_and_complete(tmp_path):
    store = ChunkStore(tmp_path)
    session = store.init_upload("demo.bin", total_chunks=2)

    store.write_chunk(session.upload_id, 0, b"hello ")
    store.write_chunk(session.upload_id, 1, b"world")

    destination = store.complete(session.upload_id)

    assert destination.read_bytes() == b"hello world"
    assert not (tmp_path / ".uploads" / session.upload_id).exists()


def test_incomplete_upload_is_rejected(tmp_path):
    store = ChunkStore(tmp_path)
    session = store.init_upload("demo.bin", total_chunks=2)
    store.write_chunk(session.upload_id, 0, b"only one")

    with pytest.raises(UploadIncompleteError):
        store.complete(session.upload_id)


def test_filename_traversal_is_rejected(tmp_path):
    store = ChunkStore(tmp_path)

    with pytest.raises(PathViolationError):
        store.init_upload("../escape.txt", total_chunks=1)


def test_unknown_upload_is_rejected(tmp_path):
    store = ChunkStore(tmp_path)

    with pytest.raises(UploadNotFoundError):
        store.write_chunk("does-not-exist", 0, b"data")


def test_duplicate_destination_is_rejected(tmp_path):
    store = ChunkStore(tmp_path)
    first = store.init_upload("same.txt", total_chunks=1)
    store.write_chunk(first.upload_id, 0, b"first")
    store.complete(first.upload_id)

    second = store.init_upload("same.txt", total_chunks=1)
    store.write_chunk(second.upload_id, 0, b"second")

    with pytest.raises(FileExistsError):
        store.complete(second.upload_id)
