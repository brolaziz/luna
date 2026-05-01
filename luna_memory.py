"""Suhbat tarixi: har bir chat uchun oxirgi 10 ta xabar (MongoDB yoki xotira)."""

from __future__ import annotations

import asyncio
import logging
import os
from collections import deque
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)

_MAX_MESSAGES = 10


def chat_memory_key(chat_type: str, chat_id: int) -> str:
    return f"{chat_type}:{chat_id}"


class ChatMemory:
    """
    chat_history kolleksiyasi: hujjat _id = chat_key, messages = [{role, content}, ...]
    Mongo yo'qida: defaultdict deque bilan sessiya xotirasi.
    """

    def __init__(self, db: Any) -> None:
        self._db = db
        self._coll_name = os.environ.get("MONGO_CHAT_HISTORY_COLLECTION", "chat_history")
        self._local: dict[str, deque[dict[str, str]]] = {}
        self._lock = asyncio.Lock()

    def _local_get(self, chat_key: str) -> list[dict[str, str]]:
        dq = self._local.get(chat_key)
        if not dq:
            return []
        return [{"role": m["role"], "content": m["content"]} for m in dq]

    async def get_recent_for_llm(self, chat_key: str) -> list[dict[str, str]]:
        """Oxirgi 10 xabar — faqat role/content (OpenAI format)."""
        if self._db is None:
            async with self._lock:
                return self._local_get(chat_key)

        try:
            coll = self._db[self._coll_name]
            doc = await coll.find_one({"_id": chat_key})
            if not doc:
                return []
            raw = doc.get("messages") or []
            out: list[dict[str, str]] = []
            for m in raw[-_MAX_MESSAGES:]:
                r, c = m.get("role"), m.get("content")
                if r in ("user", "assistant") and isinstance(c, str) and c.strip():
                    out.append({"role": r, "content": c[:12000]})
            return out
        except Exception as e:
            log.warning("chat_history o'qilmadi (%s): %s", chat_key, e)
            return []

    async def append_exchange(
        self,
        chat_key: str,
        user_content: str,
        assistant_content: str,
    ) -> None:
        """Foydalanuvchi + yordamchi javobni qo'shadi; jami oxirgi 10 xabar."""
        u = (user_content or "")[:12000]
        a = (assistant_content or "")[:12000]
        if not u and not a:
            return

        if self._db is None:
            async with self._lock:
                dq = self._local.setdefault(chat_key, deque(maxlen=_MAX_MESSAGES))
                if u:
                    dq.append({"role": "user", "content": u})
                if a:
                    dq.append({"role": "assistant", "content": a})
            return

        try:
            coll = self._db[self._coll_name]
            each: list[dict[str, Any]] = []
            if u:
                each.append(
                    {
                        "role": "user",
                        "content": u,
                        "at": datetime.now(timezone.utc),
                    }
                )
            if a:
                each.append(
                    {
                        "role": "assistant",
                        "content": a,
                        "at": datetime.now(timezone.utc),
                    }
                )
            if not each:
                return
            await coll.update_one(
                {"_id": chat_key},
                {
                    "$push": {
                        "messages": {
                            "$each": each,
                            "$slice": -_MAX_MESSAGES,
                        }
                    }
                },
                upsert=True,
            )
        except Exception as e:
            log.warning("chat_history yozilmadi (%s): %s", chat_key, e)

    async def clear_chat(self, chat_key: str) -> None:
        """Joriy chat tarixini butunlay o'chiradi."""
        if self._db is None:
            async with self._lock:
                self._local.pop(chat_key, None)
            return
        try:
            coll = self._db[self._coll_name]
            await coll.delete_one({"_id": chat_key})
        except Exception as e:
            log.warning("chat_history o'chirilmadi (%s): %s", chat_key, e)
