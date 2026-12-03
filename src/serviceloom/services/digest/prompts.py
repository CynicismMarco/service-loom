"""Prompts used by the digest pipeline."""

SYSTEM_PROMPT = (
    "你是一名严谨的技术文档编辑，擅长阅读 Markdown 格式的研究报告、"
    "技术文档与规范说明，并把长文本压缩成结构清晰的中文摘要与导读。"
)

USER_TEMPLATE = """请阅读下面的文档，并严格按指定格式输出。

文档标题：{title}

文档正文：
---
{content}
---

输出要求：
1. 使用两个一级标题，依次为 `# 摘要` 和 `# 导读`。
2. `# 摘要` 用一段简洁的中文概括研究背景、目标、方法和主要结论。
3. `# 导读` 用编号列表给出关键方法、实验设置和结论，尽量保留原文中的关键数据。
4. 不要输出标题以外的解释，不要使用代码块包裹结果。
"""


def build_user_prompt(title: str, content: str) -> str:
    return USER_TEMPLATE.format(title=title or "未命名文档", content=content)
