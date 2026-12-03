"""Parse model output into abstract and guide sections."""

import re

from serviceloom.core.errors import DigestFormatError

_ABSTRACT_PATTERN = re.compile(
    r"^#{1,2}\s*摘要\s*$\s*(.*?)(?=^#{1,2}\s*导读\s*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
_GUIDE_PATTERN = re.compile(
    r"^#{1,2}\s*导读\s*$\s*(.*)\Z",
    re.MULTILINE | re.DOTALL,
)


def parse_digest(text: str) -> tuple[str, str]:
    """Return ``(abstract, guide)`` or raise ``DigestFormatError``."""
    if not text or not text.strip():
        raise DigestFormatError("模型返回为空")

    abstract_match = _ABSTRACT_PATTERN.search(text)
    guide_match = _GUIDE_PATTERN.search(text)
    if not abstract_match or not guide_match:
        raise DigestFormatError("模型输出缺少“摘要”或“导读”标题")

    abstract = abstract_match.group(1).strip()
    guide = guide_match.group(1).strip()
    if not abstract or not guide:
        raise DigestFormatError("摘要或导读内容为空")
    return abstract, guide
