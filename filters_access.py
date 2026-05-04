"""Ruxsat filtrlari: admin, guruhda Luna / reply, buyruqlar."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from aiogram.filters import BaseFilter
from aiogram.types import Message

from luna_groups import AllowedGroupsStore
from luna_state import parse_schedule_command
from luna_whitelist_cmd import parse_luna_whitelist_argv

if TYPE_CHECKING:
    from aiogram import Bot


def _uid(message: Message) -> int | None:
    u = message.from_user
    return u.id if u else None


class IsAdmin(BaseFilter):
    def __init__(self, admin_ids: frozenset[int]) -> None:
        self.admin_ids = admin_ids

    async def __call__(self, message: Message) -> bool:
        uid = _uid(message)
        return uid is not None and uid in self.admin_ids


class IsNotAdmin(BaseFilter):
    def __init__(self, admin_ids: frozenset[int]) -> None:
        self.admin_ids = admin_ids

    async def __call__(self, message: Message) -> bool:
        uid = _uid(message)
        return uid is not None and uid not in self.admin_ids


def looks_like_command(text: str | None) -> bool:
    if not text or not text.startswith("/"):
        return False
    rest = text[1:].split()[0] if text else ""
    if not rest:
        return False
    cmd = rest.split("@", 1)[0]
    return bool(cmd) and cmd.replace("_", "").isalnum()


# Luna, luna, Lunam, Luna? va shu kabi — "lunatic" kabi so'zlarga tushmaydi
_LUNA_WORD = re.compile(r"(?i)(?<![a-z0-9_@])(?:lunam\b|luna\b)")


def luna_name_in_text(text: str | None) -> bool:
    if not text:
        return False
    return bool(_LUNA_WORD.search(text))


def is_sticker_or_gif_message(message: Message) -> bool:
    """Stiker yoki GIF (animation / gif hujjat) — Luna javob bermaydi."""
    if message.sticker is not None:
        return True
    if message.animation is not None:
        return True
    d = message.document
    if d is not None:
        mt = (d.mime_type or "").lower()
        if mt == "image/gif":
            return True
        fn = (d.file_name or "").lower()
        if fn.endswith(".gif"):
            return True
    return False


def _entity_type_value(entity: object) -> str:
    t = getattr(entity, "type", "")
    if hasattr(t, "value"):
        return str(getattr(t, "value"))
    return str(t)


def _bot_mentioned_in_body(
    body: str,
    entities: list | None,
    *,
    bot_id: int,
    bot_username_lower: str,
) -> bool:
    if not body or not entities:
        return False
    tag = f"@{bot_username_lower}" if bot_username_lower else ""
    for e in entities:
        tv = _entity_type_value(e)
        if tv == "text_mention":
            u = getattr(e, "user", None)
            if u is not None and getattr(u, "id", None) == bot_id:
                return True
        if tv == "mention" and tag:
            frag = body[e.offset : e.offset + e.length]
            if frag.lower() == tag:
                return True
    return False


class GroupLunaConversation(BaseFilter):
    """
    Guruh/superguruh: admin har doim (luna_whitelist CLI bundan mustasno — bot.py).
    Boshqalar: bot xabariga reply, @bot_username mention yoki matnda «Luna»/«Lunam».
    admin_only_replies yoqilgan guruhda: faqat loyiha admini (ADMIN_ID), boshqalar emas.
    """

    def __init__(
        self,
        admin_ids: frozenset[int],
        groups: AllowedGroupsStore | None = None,
    ) -> None:
        self.admin_ids = admin_ids
        self.groups = groups
        self._me_cache: object | None = None

    async def _me(self, bot: "Bot") -> object:
        if self._me_cache is None:
            self._me_cache = await bot.get_me()
        return self._me_cache

    async def __call__(self, message: Message, bot: "Bot") -> bool:
        if is_sticker_or_gif_message(message):
            return False
        text = message.text or message.caption
        if looks_like_command(text):
            return False
        uid = _uid(message)
        if self.groups is not None:
            try:
                if await self.groups.get_admin_only_replies(message.chat.id):
                    if uid is None or uid not in self.admin_ids:
                        return False
            except Exception:
                pass
        if uid is not None and uid in self.admin_ids:
            if parse_luna_whitelist_argv(message) is not None:
                return False
            return True
        r = message.reply_to_message
        if r and r.from_user and r.from_user.id == bot.id:
            return True
        me = await self._me(bot)
        me_id = getattr(me, "id", 0)
        me_un = (getattr(me, "username", None) or "").lower()
        if message.text and message.entities:
            if _bot_mentioned_in_body(
                message.text, message.entities, bot_id=me_id, bot_username_lower=me_un
            ):
                return True
        if message.caption and message.caption_entities:
            if _bot_mentioned_in_body(
                message.caption,
                message.caption_entities,
                bot_id=me_id,
                bot_username_lower=me_un,
            ):
                return True
        if luna_name_in_text(text) or luna_name_in_text(message.caption):
            return True
        return False


class ExcludeLunaWhitelistCliForAdminChat(BaseFilter):
    """Admin matnida luna_whitelist bo'lsa False (suhbat handleriga yo'naltirmaslik)."""

    def __init__(self, admin_ids: frozenset[int]) -> None:
        self.admin_ids = admin_ids

    async def __call__(self, message: Message) -> bool:
        if _uid(message) not in self.admin_ids:
            return True
        return parse_luna_whitelist_argv(message) is None


class IsAdminLunaWhitelistCli(BaseFilter):
    """Faqat admin va `luna_whitelist ...` matni."""

    def __init__(self, admin_ids: frozenset[int]) -> None:
        self.admin_ids = admin_ids

    async def __call__(self, message: Message) -> bool:
        if _uid(message) not in self.admin_ids:
            return False
        return parse_luna_whitelist_argv(message) is not None


class HasScheduleIntent(BaseFilter):
    """Admin jadval matni (luna_state.parse_schedule_command)."""

    async def __call__(self, message: Message) -> bool:
        t = message.text or message.caption or ""
        return parse_schedule_command(t) is not None


class LooksLikeTelegramCommand(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return looks_like_command(message.text)
