"""Ruxsat berilmagan guruhda foydalanuvchi xabarlarini kutish rejimida to'xtatish."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import Message, TelegramObject

from luna_format import escape_markdown_v2

log = logging.getLogger(__name__)

_WAIT = "Admin tasdiqlashini kutyapman..."


class GroupWhitelistMiddleware(BaseMiddleware):
    def __init__(
        self,
        admin_ids: frozenset[int],
        groups_store: Any,
        *,
        wait_hint_tracker: Any | None = None,
    ) -> None:
        self.admin_ids = admin_ids
        self.groups = groups_store
        self._wait_hints = wait_hint_tracker

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        chat = event.chat
        if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            return await handler(event, data)

        uid = event.from_user.id if event.from_user else None
        if uid is not None and uid in self.admin_ids:
            return await handler(event, data)

        allowed = await self.groups.is_allowed(chat.id)
        if allowed:
            return await handler(event, data)

        bot = data.get("bot")
        if bot is None:
            return None

        if self._wait_hints is not None and self._wait_hints.should_send_wait_hint(
            chat.id
        ):
            try:
                await bot.send_message(
                    chat.id,
                    escape_markdown_v2(_WAIT),
                    parse_mode="MarkdownV2",
                )
            except Exception as e:
                log.debug("Kutish xabari yuborilmadi: %s", e)

        return None
