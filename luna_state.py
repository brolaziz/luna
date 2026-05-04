"""Luna ish vaqti holati: MongoDB (Motor) yoki xotira fallback."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from typing import Any
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

_TIME_UNTIL = re.compile(
    r"(?:soat|vaqt)\s*(\d{1,2})\s*:\s*(\d{2})\s*(?:gacha|cha|qadar|oldinga)",
    re.IGNORECASE,
)
_TIME_UNTIL_LOOSE = re.compile(
    r"(\d{1,2})\s*:\s*(\d{2})\s*(?:gacha|cha|qadar)",
    re.IGNORECASE,
)
_DEACTIVATE = re.compile(
    r"\b(?:noaktiv|nofaol|to['\u2019]?xtat|to['\u2019]?xta|muzlat)\b",
    re.IGNORECASE,
)
_ACTIVATE_OPEN = re.compile(
    r"(?:cheksiz|doimiy|vaqt\s*cheklovi\s*yo['\u2019]?q|unlimited)",
    re.IGNORECASE,
)


def _allow_loose_time(t: str) -> bool:
    x = t.lower()
    return (
        "luna" in x
        or "soat" in x
        or "ruxsat" in x
        or "ishlash" in x
        or "ishla" in x
    )


@dataclass
class LunaState:
    is_active: bool = True
    active_until: datetime | None = None


def _default_tz() -> ZoneInfo:
    name = os.environ.get("LUNA_TIMEZONE", "Asia/Tashkent")
    try:
        return ZoneInfo(name)
    except Exception:
        log.warning("Noto'g'ri LUNA_TIMEZONE=%s, UTC ishlatiladi", name)
        return ZoneInfo("UTC")


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=dt_timezone.utc)
    return dt


class LunaStateStore:
    """
    MongoDB: kolleksiya MONGO_STATE_COLLECTION (standart luna_state), hujjat _id=singleton.
    Ulanish yo'qida yoki xato bo'lsa ichki dict.
    """

    _singleton_id = "singleton"

    def __init__(self, db: Any | None) -> None:
        self._db = db
        self._coll_name = os.environ.get("MONGO_STATE_COLLECTION", "luna_state")
        self._mem = LunaState()
        self._lock = asyncio.Lock()

    def _doc_to_state(self, doc: dict[str, Any] | None) -> LunaState:
        if not doc:
            return LunaState()
        ia = bool(doc.get("is_active", True))
        au_raw = doc.get("active_until")
        if au_raw is None:
            return LunaState(is_active=ia, active_until=None)
        if isinstance(au_raw, datetime):
            return LunaState(is_active=ia, active_until=_aware(au_raw))
        return LunaState(is_active=ia, active_until=None)

    async def refresh_expiry(self) -> LunaState:
        tz = _default_tz()
        now = datetime.now(tz)

        if self._db is None:
            async with self._lock:
                if self._mem.active_until is not None and now >= self._mem.active_until:
                    self._mem.is_active = False
                    self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )

        try:
            coll = self._db[self._coll_name]
            doc = await coll.find_one({"_id": self._singleton_id})
            state = self._doc_to_state(doc)
            if state.active_until is not None and now >= state.active_until:
                await coll.update_one(
                    {"_id": self._singleton_id},
                    {"$set": {"is_active": False, "active_until": None}},
                    upsert=True,
                )
                state = LunaState(is_active=False, active_until=None)
            return state
        except Exception as e:
            log.warning("Luna holat MongoDB dan o'qilmadi, xotira: %s", e)
            async with self._lock:
                if self._mem.active_until is not None and now >= self._mem.active_until:
                    self._mem.is_active = False
                    self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )

    async def set_window_until(self, until: datetime) -> LunaState:
        until = _aware(until)
        if self._db is None:
            async with self._lock:
                self._mem.is_active = True
                self._mem.active_until = until
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )
        try:
            coll = self._db[self._coll_name]
            await coll.update_one(
                {"_id": self._singleton_id},
                {
                    "$set": {
                        "is_active": True,
                        "active_until": until,
                    }
                },
                upsert=True,
            )
            return LunaState(is_active=True, active_until=until)
        except Exception as e:
            log.warning("MongoDB ga yozilmadi (set_window): %s", e)
            async with self._lock:
                self._mem.is_active = True
                self._mem.active_until = until
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )

    async def deactivate(self) -> LunaState:
        if self._db is None:
            async with self._lock:
                self._mem.is_active = False
                self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )
        try:
            coll = self._db[self._coll_name]
            await coll.update_one(
                {"_id": self._singleton_id},
                {"$set": {"is_active": False, "active_until": None}},
                upsert=True,
            )
            return LunaState(is_active=False, active_until=None)
        except Exception as e:
            log.warning("MongoDB ga yozilmadi (deactivate): %s", e)
            async with self._lock:
                self._mem.is_active = False
                self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )

    async def activate_open_ended(self) -> LunaState:
        if self._db is None:
            async with self._lock:
                self._mem.is_active = True
                self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )
        try:
            coll = self._db[self._coll_name]
            await coll.update_one(
                {"_id": self._singleton_id},
                {"$set": {"is_active": True, "active_until": None}},
                upsert=True,
            )
            return LunaState(is_active=True, active_until=None)
        except Exception as e:
            log.warning("MongoDB ga yozilmadi (activate_open): %s", e)
            async with self._lock:
                self._mem.is_active = True
                self._mem.active_until = None
                return LunaState(
                    is_active=self._mem.is_active,
                    active_until=self._mem.active_until,
                )


def check_working_hours(state: LunaState, now: datetime | None = None) -> bool:
    tz = _default_tz()
    now = now or datetime.now(tz)
    if not state.is_active:
        return False
    if state.active_until is None:
        return True
    return now < state.active_until


def schedule_preset_until(hh: int, mm: int, tz: ZoneInfo | None = None) -> datetime | None:
    """Bugun yoki ertaga shu soatgacha (parse_schedule_command bilan bir xil mantiq)."""
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    tz = tz or _default_tz()
    n = datetime.now(tz)
    target_dt = datetime.combine(n.date(), time(hh, mm, tzinfo=tz))
    if target_dt <= n:
        target_dt = datetime.combine(
            n.date() + timedelta(days=1), time(hh, mm, tzinfo=tz)
        )
    return target_dt


def parse_schedule_command(text: str) -> tuple[str, Any] | None:
    t = (text or "").strip()
    if not t:
        return None

    m = _TIME_UNTIL.search(t) or (
        _TIME_UNTIL_LOOSE.search(t) if _allow_loose_time(t) else None
    )
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        tz = _default_tz()
        n = datetime.now(tz)
        target_dt = datetime.combine(n.date(), time(hh, mm, tzinfo=tz))
        if target_dt <= n:
            target_dt = datetime.combine(
                n.date() + timedelta(days=1), time(hh, mm, tzinfo=tz)
            )
        return ("until", target_dt)

    if _DEACTIVATE.search(t):
        return ("deactivate", None)

    if _ACTIVATE_OPEN.search(t):
        return ("activate_open", None)

    return None


def format_status(state: LunaState) -> str:
    tz = _default_tz()
    if not state.is_active and state.active_until is None:
        return "Holat: nofaol (jadval yo'q)."
    if state.active_until is None and state.is_active:
        return "Holat: faol (vaqt cheklovi yo'q)."
    au = state.active_until
    if au is None:
        return "Holat: nofaol."
    local = au.astimezone(tz)
    return (
        f"Holat: {'faol' if state.is_active else 'nofaol'}.\n"
        f"Faollik tugashi: {local.strftime('%Y-%m-%d %H:%M %Z')}"
    )
