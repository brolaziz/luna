"""Har bir xabarda check_working_hours va admin bypass (holat/jadval)."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from luna_state import LunaStateStore, check_working_hours

log = logging.getLogger(__name__)


def _is_admin(uid: int | None, admin_ids: frozenset[int]) -> bool:
    return uid is not None and uid in admin_ids


class LunaGateMiddleware(BaseMiddleware):
    """
    Admin: har doim handlerlar ishlaydi (global imtiyoz).
    Boshqalar: faqat ish vaqti (luna_working) ichida.
    data['luna_state'], data['luna_working']
    """

    def __init__(self, admin_ids: frozenset[int], store: LunaStateStore) -> None:
        self.admin_ids = admin_ids
        self.store = store

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        state = await self.store.refresh_expiry()
        data["luna_state"] = state
        working = check_working_hours(state)
        data["luna_working"] = working

        uid = event.from_user.id if event.from_user else None
        if _is_admin(uid, self.admin_ids):
            return await handler(event, data)

        if not working:
            return None

        return await handler(event, data)
