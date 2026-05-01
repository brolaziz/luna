"""Telegram MarkdownV2 uchun matnni xavfsiz qilish."""

from __future__ import annotations

# https://core.telegram.org/bots/api — MarkdownV2 da maxsus belgilar
_MDV2_SPECIAL = frozenset("_*[]()~`>#+-=|{}.!")


def escape_markdown_v2(text: str) -> str:
    """
    Barcha xavfsizlik talab qilinadigan belgilarni \\ bilan qoplaydi:
    _ * [ ] ( ) ~ ` > # + - = | { } . !
    Avvalo teskari chiziq \\ ikkilanadi.
    """
    if not text:
        return ""
    out: list[str] = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch in _MDV2_SPECIAL:
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)
