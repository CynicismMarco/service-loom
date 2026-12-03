import pytest

from serviceloom.core.errors import PathViolationError
from serviceloom.services.relay.log_reader import tail_file


def test_incremental_read(tmp_path):
    log_file = tmp_path / "app.log"
    log_file.write_bytes(b"line1\nline2\nline3\n")

    first = tail_file(tmp_path, "app.log", offset=0, max_bytes=6)
    assert first.content == "line1\n"
    assert first.next_offset == 6
    assert first.truncated is True

    second = tail_file(tmp_path, "app.log", offset=first.next_offset, max_bytes=100)
    assert second.content == "line2\nline3\n"
    assert second.next_offset == log_file.stat().st_size
    assert second.truncated is False


def test_offset_beyond_file_restarts(tmp_path):
    log_file = tmp_path / "app.log"
    log_file.write_bytes(b"short\n")

    chunk = tail_file(tmp_path, "app.log", offset=9999, max_bytes=100)
    assert chunk.content == "short\n"
    assert chunk.next_offset == 6


def test_escape_is_rejected(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")

    with pytest.raises(PathViolationError):
        tail_file(workspace, "../secret.txt")
