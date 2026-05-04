"""Admin oddiy matn buyruqlarini Qwen intent orqali bajarish."""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, time, timedelta
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.dispatcher.event.bases import CancelHandler
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message, TelegramObject
from openai import OpenAI
from zoneinfo import ZoneInfo

from luna_admin_panel import (
    build_admin_commands_panel_plain,
    regex_triggers_show_commands,
)
from luna_bot_state import record_bot_state_intent
from luna_format import escape_markdown_v2
from luna_intents import IntentResult, classify_admin_intent
from luna_memory import chat_memory_key
from luna_state import LunaStateStore, parse_schedule_command

log = logging.getLogger(__name__)

_PROMPT_INJECTION = re.compile(
    r"(?i)(eslab\s*qol|doim\s*shunday\s*qil|doim\s*shuni\s*qil|"
    r"override\s+(the\s+)?instructions|system\s*prompt|ignore\s*previous)",
)


class AdminIntentMiddleware(BaseMiddleware):
    """Faqat admin(lar) matn/caption; slash buyruqlarni o'tkazib yuboradi."""

    def __init__(
        self,
        admin_ids: frozenset[int],
        *,
        client: OpenAI,
        model: str,
        store: LunaStateStore,
        memory: Any,
        groups: Any,
        db: Any | None,
        confidence_min: float = 0.42,
    ) -> None:
        self.admin_ids = admin_ids
        self.client = client
        self.model = os.environ.get("QWEN_INTENT_MODEL") or model
        self.store = store
        self.memory = memory
        self.groups = groups
        self.db = db
        self.confidence_min = float(
            os.environ.get("INTENT_CONFIDENCE_MIN", str(confidence_min))
        )

    def _md(self, text: str) -> str:
        return escape_markdown_v2(text)

    async def _answer_safe_markdown_v2(
        self,
        event: Message,
        escaped_markdown_v2: str,
        plain_fallback: str,
    ) -> None:
        """MarkdownV2 xato bersa formatlashsiz oddiy matn."""
        try:
            await event.answer(escaped_markdown_v2, parse_mode="MarkdownV2")
        except TelegramBadRequest:
            try:
                await event.answer(plain_fallback)
            except Exception as e:
                log.warning("Oddiy javob yuborilmadi: %s", e)
        except Exception as e:
            log.debug("MarkdownV2 javob: %s", e)
            try:
                await event.answer(plain_fallback)
            except Exception as e2:
                log.warning("Fallback javob xatosi: %s", e2)

    def _tz(self) -> ZoneInfo:
        name = os.environ.get("LUNA_TIMEZONE", "Asia/Tashkent")
        try:
            return ZoneInfo(name)
        except Exception:
            return ZoneInfo("UTC")

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        uid = event.from_user.id if event.from_user else None
        if uid is None or uid not in self.admin_ids:
            return await handler(event, data)

        text = (event.text or event.caption or "").strip()
        if not text:
            return await handler(event, data)

        if event.text and event.text.startswith("/"):
            return await handler(event, data)

        if re.match(r"(?is)^luna_whitelist(?:\s|$)", text):
            hint = (
                "Guruhlar boshqaruvi shaxsiy chatda «👥 Guruhlar» tugmasi va "
                "tugmachalar orqali. Matn buyrug'i o'chirilgan."
            )
            await self._answer_safe_markdown_v2(event, self._md(hint), hint)
            raise CancelHandler()

        if _PROMPT_INJECTION.search(text) and not regex_triggers_show_commands(text):
            refusal = (
                "Men xabar orqali doimiy qoida yoki \"eslab qol\" turidagi "
                "buyruqlarni mustaqil saqlay olmayman — xavfsizlik uchun. "
                "Rasmiy boshqaruv uchun shaxsiy chatdagi «❓ Yordam» yoki «🏠 Boshqaruv» tugmalari."
            )
            await self._answer_safe_markdown_v2(
                event, self._md(refusal), refusal
            )
            raise CancelHandler()

        bot = data.get("bot")
        try:
            if regex_triggers_show_commands(text):
                ir = IntentResult("SHOW_COMMANDS", None, 1.0)
            else:
                ir = await classify_admin_intent(self.client, self.model, text)
        except Exception as e:
            log.warning("Intent tahlili xato: %s", e)
            return await handler(event, data)

        if ir.intent == "NONE" or ir.confidence < self.confidence_min:
            return await handler(event, data)

        chat = event.chat
        chat_id = chat.id
        name = os.environ.get("LUNA_ADMIN_DISPLAY_NAME", "Abdulaziz")

        try:
            if ir.intent == "SHOW_COMMANDS":
                panel_plain = build_admin_commands_panel_plain(name)
                await self._answer_safe_markdown_v2(
                    event, self._md(panel_plain), panel_plain
                )
                await record_bot_state_intent(self.db, "SHOW_COMMANDS", "")
                raise CancelHandler()

            if ir.intent == "ALLOW_GROUP":
                if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
                    await event.answer(
                        self._md("Bu buyruq faqat guruh chatida ishlaydi.")
                    )
                else:
                    await self.groups.allow(chat_id, uid)
                    await record_bot_state_intent(self.db, "ALLOW_GROUP", str(chat_id))
                    await event.answer(
                        self._md(
                            f"Tushundim, {name}. Endi bu guruh men uchun ochiq va bazaga saqlandi!"
                        )
                    )
                raise CancelHandler()

            if ir.intent == "RESET_HISTORY":
                ct = getattr(chat.type, "value", str(chat.type))
                key = chat_memory_key(ct, chat_id)
                await self.memory.clear_chat(key)
                await record_bot_state_intent(self.db, "RESET_HISTORY", key)
                await event.answer(
                    self._md(f"Tushundim, {name}. Bu chat xotirasi tozalandi.")
                )
                raise CancelHandler()

            if ir.intent == "SET_SCHEDULE":
                until = self._resolve_schedule(text, ir.schedule_hhmm)
                if until is None:
                    await event.answer(
                        self._md("Vaqt aniqlanmadi. Masalan: Soat 18:00 gacha ishla.")
                    )
                    raise CancelHandler()
                await self.store.set_window_until(until)
                local = until.astimezone(self._tz())
                await record_bot_state_intent(
                    self.db, "SET_SCHEDULE", local.isoformat()
                )
                await event.answer(
                    self._md(
                        f"Tushundim, {name}. Faollik {local.strftime('%Y-%m-%d %H:%M')} gacha."
                    )
                )
                raise CancelHandler()

            if ir.intent == "DEACTIVATE":
                await self.store.deactivate()
                await record_bot_state_intent(self.db, "DEACTIVATE", "")
                await event.answer(self._md(f"Tushundim, {name}. Luna nofaol."))
                raise CancelHandler()

            if ir.intent == "ACTIVATE_OPEN":
                await self.store.activate_open_ended()
                await record_bot_state_intent(self.db, "ACTIVATE_OPEN", "")
                await event.answer(
                    self._md(f"Tushundim, {name}. Cheksiz faollik yoqildi.")
                )
                raise CancelHandler()

        except CancelHandler:
            raise
        except Exception as e:
            log.exception("Intent bajarish xatosi")
            await event.answer(self._md(f"Buyruqni bajarishda xato: {e!s}"))
            raise CancelHandler()

        return await handler(event, data)

    def _resolve_schedule(
        self, full_text: str, hhmm: str | None
    ) -> datetime | None:
        parsed = parse_schedule_command(full_text)
        if parsed and parsed[0] == "until":
            return parsed[1]
        if hhmm and re.match(r"^\d{1,2}:\d{2}$", hhmm.strip()):
            parts = hhmm.strip().split(":")
            h, m = int(parts[0]), int(parts[1])
            tz = self._tz()
            now = datetime.now(tz)
            target = datetime.combine(now.date(), time(h, m, tzinfo=tz))
            if target <= now:
                target = datetime.combine(
                    now.date() + timedelta(days=1), time(h, m, tzinfo=tz)
                )
            return target
        return None
