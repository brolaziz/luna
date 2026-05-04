"""Web panelda saqlangan qo'shimcha LLM ko'rsatmalari (MongoDB singleton)."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

log = logging.getLogger(__name__)

_CACHE: tuple[float, str] | None = None
_TTL = 40.0


def _coll_name() -> str:
    return (
        os.environ.get("MONGO_APP_SETTINGS_COLLECTION", "luna_app_settings").strip()
        or "luna_app_settings"
    )


async def get_dynamic_system_append(db: Any | None) -> str:
    """Oxirgi web sozlamalaridan qisqa system qatori (identifikatsiya asosini almashtirmaydi)."""
    global _CACHE
    if db is None:
        return ""
    now = time.monotonic()
    if _CACHE is not None and (now - _CACHE[0]) < _TTL:
        return _CACHE[1]
    doc: dict[str, Any] | None = None
    try:
        doc = await db[_coll_name()].find_one({"_id": "singleton"})
    except Exception as e:
        log.debug("luna_app_settings o'qilmadi: %s", e)
    if not doc:
        _CACHE = (now, "")
        return ""
    parts: list[str] = []
    name = str(doc.get("bot_display_name") or "").strip()
    bio = str(doc.get("short_bio") or "").strip()
    lang = str(doc.get("language") or "").strip()
    style = str(doc.get("response_style") or "").strip().lower()
    if name:
        parts.append(
            "WEB PANEL: salomlashuvda qo'shimcha ism sifatida "
            f"«{name[:120]}» ishlatilishi mumkin (asosiy persona — Luna)."
        )
    if bio:
        parts.append(f"WEB PANEL — qisqa tavsif: {bio[:500]}")
    if lang:
        parts.append(f"WEB PANEL — til ustuvorligi: {lang[:40]}")
    if style == "short":
        parts.append("WEB PANEL — javob: imkon qadar qisqa.")
    elif style == "verbose":
        parts.append("WEB PANEL — javob: biroz batafsilroq yozish mumkin.")
    else:
        parts.append("WEB PANEL — javob: muvozanat (qisqa savolga qisqa).")
    text = "\n".join(parts)
    _CACHE = (now, text)
    return text


def invalidate_profile_cache() -> None:
    global _CACHE
    _CACHE = None
