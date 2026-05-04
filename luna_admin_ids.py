"""ADMIN_ID / ADMIN_IDS — bot va Web App uchun bir xil admin to'plami."""

from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)


def read_admin_ids() -> frozenset[int]:
    """ADMIN_ID yoki ADMIN_USER_ID majburiy; ADMIN_IDS qo'shimcha adminlar (vergul bilan)."""
    ids: set[int] = set()
    for key in ("ADMIN_ID", "ADMIN_USER_ID"):
        raw = (os.environ.get(key) or "").strip()
        if raw.lstrip("-").isdigit():
            ids.add(int(raw))
    extra = (os.environ.get("ADMIN_IDS") or "").strip()
    if extra:
        for part in extra.split(","):
            p = part.strip()
            if p.lstrip("-").isdigit():
                ids.add(int(p))
    if not ids:
        log.error(".env da ADMIN_ID yoki ADMIN_USER_ID kerak.")
        raise SystemExit(1)
    return frozenset(ids)


def primary_admin_id(admin_ids: frozenset[int]) -> int:
    """Birinchi navbatdagi xabarlar uchun (PRIMARY_ADMIN_ID bo'lsa va ro'yxatda bo'lsa)."""
    raw = (os.environ.get("PRIMARY_ADMIN_ID") or "").strip()
    if raw.lstrip("-").isdigit():
        v = int(raw)
        if v in admin_ids:
            return v
    return min(admin_ids)
