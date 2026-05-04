"""Ruxsat etilgan guruhlar (allowed_groups) — MongoDB yoki qat'iy xotira."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)

_MAX_LIST = 500


class GroupWaitHintTracker:
    """Tasdiqlanmagan guruhda 'kutyapman' xabarini sessiya bo'yicha bir marta yuborish."""

    def __init__(self) -> None:
        self._hint_sent: set[int] = set()

    def should_send_wait_hint(self, chat_id: int) -> bool:
        if chat_id in self._hint_sent:
            return False
        self._hint_sent.add(chat_id)
        return True

    def reset_chat(self, chat_id: int) -> None:
        self._hint_sent.discard(chat_id)


class AllowedGroupsStore:
    """Kolleksiya: MONGO_ALLOWED_GROUPS_COLLECTION (standart: allowed_groups), _id = chat_id (int)."""

    def __init__(self, db: Any | None) -> None:
        self._db = db
        self._coll = os.environ.get("MONGO_ALLOWED_GROUPS_COLLECTION", "allowed_groups")
        self._local: set[int] = set()
        self._local_meta: dict[int, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def is_allowed(self, chat_id: int) -> bool:
        if self._db is None:
            async with self._lock:
                return chat_id in self._local
        try:
            doc = await self._db[self._coll].find_one({"_id": chat_id})
            return doc is not None
        except Exception as e:
            log.warning("allowed_groups o'qilmadi: %s", e)
            return False

    async def allow(self, chat_id: int, admin_id: int) -> None:
        if self._db is None:
            async with self._lock:
                self._local.add(chat_id)
            return
        try:
            await self._db[self._coll].update_one(
                {"_id": chat_id},
                {
                    "$set": {
                        "allowed_at": datetime.now(timezone.utc),
                        "allowed_by": admin_id,
                    }
                },
                upsert=True,
            )
        except Exception as e:
            log.warning("allowed_groups yozilmadi: %s", e)
            async with self._lock:
                self._local.add(chat_id)

    async def get_admin_only_replies(self, chat_id: int) -> bool:
        """Guruhda yoqilgan bo'lsa, Luna faqat .env adminiga javob beradi."""
        if self._db is None:
            async with self._lock:
                if chat_id not in self._local:
                    return False
                return bool(self._local_meta.get(chat_id, {}).get("admin_only_replies"))
        try:
            doc = await self._db[self._coll].find_one(
                {"_id": chat_id}, {"admin_only_replies": 1}
            )
            return bool(doc and doc.get("admin_only_replies"))
        except Exception as e:
            log.warning("admin_only_replies o'qilmadi: %s", e)
            return False

    async def set_admin_only_replies(self, chat_id: int, enabled: bool) -> bool:
        """Faqat whitelistdagi guruh uchun. Muvaffaqiyat: True."""
        if self._db is None:
            async with self._lock:
                if chat_id not in self._local:
                    return False
                self._local_meta.setdefault(chat_id, {})["admin_only_replies"] = enabled
                return True
        try:
            res = await self._db[self._coll].update_one(
                {"_id": chat_id},
                {"$set": {"admin_only_replies": enabled}},
            )
            return bool(res.matched_count)
        except Exception as e:
            log.warning("admin_only_replies yozilmadi: %s", e)
            return False

    async def disallow(self, chat_id: int) -> None:
        if self._db is None:
            async with self._lock:
                self._local.discard(chat_id)
                self._local_meta.pop(chat_id, None)
            return
        try:
            await self._db[self._coll].delete_one({"_id": chat_id})
        except Exception as e:
            log.warning("allowed_groups o'chirilmadi: %s", e)
            async with self._lock:
                self._local.discard(chat_id)
                self._local_meta.pop(chat_id, None)

    async def list_all(self) -> list[dict[str, Any]]:
        if self._db is None:
            async with self._lock:
                out: list[dict[str, Any]] = []
                for cid in sorted(self._local):
                    row: dict[str, Any] = {
                        "_id": cid,
                        "allowed_at": None,
                        "allowed_by": None,
                    }
                    meta = self._local_meta.get(cid)
                    if meta:
                        if meta.get("note"):
                            row["note"] = meta["note"]
                        if meta.get("admin_only_replies"):
                            row["admin_only_replies"] = True
                    out.append(row)
                return out
        try:
            cur = self._db[self._coll].find().sort("_id", 1).limit(_MAX_LIST)
            return await cur.to_list(length=_MAX_LIST)
        except Exception as e:
            log.warning("allowed_groups ro'yxati: %s", e)
            return []

    async def set_note(self, chat_id: int, note: str) -> bool:
        if self._db is None:
            async with self._lock:
                if chat_id not in self._local:
                    return False
                self._local_meta.setdefault(chat_id, {})["note"] = note
                return True
        try:
            res = await self._db[self._coll].update_one(
                {"_id": chat_id}, {"$set": {"note": note}}
            )
            return bool(res.matched_count)
        except Exception as e:
            log.warning("allowed_groups note: %s", e)
            return False
