"""Incremental log reading with a workspace boundary."""

from pathlib import Path

from serviceloom.core.models import LogChunk
from serviceloom.services.relay.paths import resolve_within


def tail_file(
    root: Path,
    relative_path: str,
    offset: int = 0,
    max_bytes: int = 64 * 1024,
) -> LogChunk:
    path = resolve_within(root, relative_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))

    file_size = path.stat().st_size
    if offset < 0 or offset > file_size:
        offset = 0

    with path.open("rb") as handle:
        handle.seek(offset)
        data = handle.read(max_bytes)

    next_offset = offset + len(data)
    return LogChunk(
        content=data.decode("utf-8", errors="replace"),
        next_offset=next_offset,
        file_size=file_size,
        truncated=next_offset < file_size,
    )
