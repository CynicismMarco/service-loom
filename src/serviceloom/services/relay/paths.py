"""Path helpers that keep all file access inside a workspace."""

from pathlib import Path

from serviceloom.core.errors import PathViolationError


def resolve_within(root: Path, relative: str) -> Path:
    """Resolve ``relative`` under ``root`` and reject escapes."""
    if not relative or not relative.strip():
        raise PathViolationError("路径不能为空")

    root = root.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise PathViolationError(f"路径越界: {relative}") from exc
    return candidate
