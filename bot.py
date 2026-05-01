"""
Luna Telegram bot (aiogram 3.x): MongoDB, suhbat xotirasi, Qwen, MarkdownV2.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dotenv import load_dotenv
from openai import OpenAI

from filters_access import (
    ExcludeLunaWhitelistCliForAdminChat,
    GroupLunaConversation,
    HasScheduleIntent,
    IsAdmin,
    IsAdminLunaWhitelistCli,
    is_sticker_or_gif_message,
    looks_like_command,
)
from luna_db import close_mongo_client, init_mongodb
from luna_format import escape_markdown_v2
from luna_groups import AllowedGroupsStore, GroupWaitHintTracker
from luna_memory import ChatMemory
from luna_prompt import (
    LUNA_IDENTITY_PERSONALITY_SYSTEM_APPEND,
    LUNA_IDENTITY_STRICT_SYSTEM_APPEND,
    LUNA_MANBA_CONTEXT_PREFIX,
    LUNA_PER_TURN_IDENTITY,
    LUNA_SYSTEM_PROMPT,
    get_forced_identity_fallback_reply,
    output_needs_identity_force_override,
    user_message_triggers_identity_guard,
)
from luna_state import (
    LunaStateStore,
    format_status,
    parse_schedule_command,
)
from luna_whitelist_cmd import execute_luna_whitelist, parse_luna_whitelist_argv
from luna_social import analyze_group_social
from luna_tools import (
    build_extra_context,
    maybe_react_to_user_message,
    react_positive_warm_random,
)
from middleware_admin_intent import AdminIntentMiddleware
from middleware_gate import LunaGateMiddleware
from middleware_group_whitelist import GroupWhitelistMiddleware

load_dotenv(Path(__file__).resolve().parent / ".env")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

_PRIVATE = F.chat.type == ChatType.PRIVATE
_GROUP = F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP})


def _read_admin_id() -> int:
    raw = os.environ.get("ADMIN_ID") or os.environ.get("ADMIN_USER_ID")
    if not raw or not str(raw).strip().lstrip("-").isdigit():
        log.error(".env da ADMIN_ID yoki ADMIN_USER_ID kerak.")
        raise SystemExit(1)
    return int(raw)


def _qwen_client() -> tuple[OpenAI, str]:
    key = (
        os.environ.get("QWEN_API_KEY")
        or os.environ.get("QWEEN_API_KEY")
        or os.environ.get("DASHSCOPE_API_KEY")
    )
    if not key:
        raise SystemExit("QWEN_API_KEY (yoki DASHSCOPE_API_KEY) .env da yo'q.")
    base = os.environ.get(
        "QWEN_BASE_URL",
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    )
    model = os.environ.get("QWEN_MODEL", "qwen-max")
    return OpenAI(api_key=key, base_url=base), model


def _md(text: str) -> str:
    return escape_markdown_v2(text)


async def _reply_safe_markdown_v2(message: Message, plain_text: str) -> None:
    """MarkdownV2 xato bo'lsa formatlashsiz oddiy matn (100% yetkazish)."""
    esc = _md(plain_text)
    try:
        await message.reply(esc, parse_mode="MarkdownV2")
    except TelegramBadRequest:
        try:
            await message.reply(plain_text)
        except Exception as e:
            log.warning("Javob yuborilmadi: %s", e)
    except Exception as e:
        log.debug("reply MarkdownV2: %s", e)
        try:
            await message.reply(plain_text)
        except Exception as e2:
            log.warning("Plain javob ham yuborilmadi: %s", e2)


def _memory_key(message: Message) -> str:
    ct = message.chat.type
    tval = getattr(ct, "value", str(ct))
    return f"{tval}:{message.chat.id}"


def _admin_mention_username() -> str:
    return (os.environ.get("LUNA_ADMIN_USERNAME") or "coderceo").lstrip("@")


async def _notify_admin_forbidden(
    bot: Bot,
    admin_id: int,
    message: Message,
) -> None:
    """Guruhda taqiqlangan xabar haqida adminni shaxsiy xabar orqali xabardor qiladi."""
    un = _admin_mention_username()
    title = (message.chat.title or "").strip() or str(message.chat.id)
    who = "?"
    if message.from_user:
        if message.from_user.username:
            who = f"@{message.from_user.username}"
        else:
            who = (message.from_user.full_name or "?")[:80]
    text = f"@{un} — taqiqlangan xabar.\n📍 {title}\n👤 {who}"
    try:
        await bot.send_message(admin_id, text, disable_web_page_preview=True)
    except Exception as e:
        log.warning("Adminni taqiqlangan xabar haqida xabarlashib bo'lmadi: %s", e)


async def ask_luna(
    client: OpenAI,
    model: str,
    user_text: str,
    extra_context: str = "",
    *,
    history: list[dict[str, str]] | None = None,
) -> str:
    loop = asyncio.get_running_loop()
    block = (user_text or "").strip()

    messages: list[dict[str, str]] = [
        {"role": "system", "content": LUNA_SYSTEM_PROMPT},
        {"role": "system", "content": LUNA_PER_TURN_IDENTITY},
    ]
    extra = (extra_context or "").strip()
    if extra:
        messages.append(
            {
                "role": "system",
                "content": f"{LUNA_MANBA_CONTEXT_PREFIX}\n{extra[:14000]}",
            }
        )
    if history:
        for h in history:
            role = h.get("role")
            content = (h.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": str(role), "content": content[:12000]})

    strict_identity, personality_focus = user_message_triggers_identity_guard(block)
    if strict_identity:
        messages.append(
            {"role": "system", "content": LUNA_IDENTITY_STRICT_SYSTEM_APPEND}
        )
    elif personality_focus:
        messages.append(
            {"role": "system", "content": LUNA_IDENTITY_PERSONALITY_SYSTEM_APPEND}
        )

    messages.append({"role": "user", "content": block[:16000]})

    maxtok = int(os.environ.get("LUNA_MAX_REPLY_TOKENS", "640"))
    maxtok = max(400, min(maxtok, 800))

    def _call() -> str:
        r = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=maxtok,
        )
        return (r.choices[0].message.content or "").strip() or "(bo'sh javob)"

    raw = await loop.run_in_executor(None, _call)
    if output_needs_identity_force_override(raw, block):
        return get_forced_identity_fallback_reply()
    return raw


async def amain() -> None:
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN .env da yo'q.")

    admin_id = _read_admin_id()
    admin_display = os.environ.get("LUNA_ADMIN_DISPLAY_NAME", "Abdulaziz")

    mongo_client, db = await init_mongodb()
    if mongo_client and db:
        log.info("[OK] MONGODB CONNECTED")
    else:
        log.info("[WARN] MONGODB OFFLINE — xotira va holat sessiyalik")

    store = LunaStateStore(db)
    memory = ChatMemory(db)
    groups = AllowedGroupsStore(db)
    wait_hints = GroupWaitHintTracker()
    qwen_client, qwen_model = _qwen_client()
    log.info("[OK] QWEN API INITIALIZED")
    log.info("[INFO] LUNA IS AWAKE (Admin: %s)", admin_display)

    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2),
    )
    dp = Dispatcher()
    is_admin = IsAdmin(admin_id)

    dp.message.middleware(LunaGateMiddleware(admin_id, store))
    dp.message.middleware(
        GroupWhitelistMiddleware(admin_id, groups, wait_hint_tracker=wait_hints)
    )
    dp.message.middleware(
        AdminIntentMiddleware(
            admin_id,
            client=qwen_client,
            model=qwen_model,
            store=store,
            memory=memory,
            groups=groups,
            db=db,
        )
    )

    def _chat_member_status(member: object) -> str:
        st = getattr(member, "status", "")
        if hasattr(st, "value"):
            return str(getattr(st, "value"))
        return str(st)

    @dp.my_chat_member()
    async def on_my_chat_member(event: ChatMemberUpdated, bot: Bot) -> None:
        if event.new_chat_member.user.id != bot.id:
            return
        chat = event.chat
        if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            return

        new_s = _chat_member_status(event.new_chat_member)
        old_s = _chat_member_status(event.old_chat_member)
        active = {"member", "administrator", "creator"}
        gone = {"left", "kicked"}

        if new_s in gone:
            wait_hints.reset_chat(chat.id)
            return

        if new_s not in active or old_s not in gone:
            return

        if await groups.is_allowed(chat.id):
            return

        inv = event.from_user
        user_name = "?"
        if inv:
            if inv.username:
                user_name = f"@{inv.username}"
            else:
                user_name = (inv.full_name or "?")[:120]

        chat_title = (chat.title or "").strip() or str(chat.id)
        body = (
            "Luna yangi guruhga qo'shildi! 🤖\n"
            f"Nomi: {chat_title}\n"
            f"ID: {chat.id}\n"
            f"Qo'shgan odam: {user_name}"
        )
        # Global MarkdownV2 guruh nomi/@username maxsus belgilari bilan yuborishni sindiradi.
        safe_body = html.escape(body, quote=False)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Qabul qilish",
                        callback_data=f"luna_ap:{chat.id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Rad etish",
                        callback_data=f"luna_dn:{chat.id}",
                    )
                ],
            ]
        )
        try:
            await bot.send_message(
                admin_id,
                safe_body,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
        except Exception as e:
            log.warning("Adminni yangi guruh haqida xabarlashib bo'lmadi: %s", e)

    @dp.callback_query(F.data.startswith("luna_ap:") | F.data.startswith("luna_dn:"))
    async def on_group_approval_callback(callback: CallbackQuery, bot: Bot) -> None:
        if callback.from_user is None or callback.from_user.id != admin_id:
            await callback.answer(
                "Faqat admin bu tugmachalarni ishlata oladi.",
                show_alert=True,
            )
            return

        data = callback.data or ""
        is_ap = data.startswith("luna_ap:")
        is_dn = data.startswith("luna_dn:")
        try:
            chat_id = int(data.split(":", 1)[1])
        except (IndexError, ValueError):
            await callback.answer("Noto'g'ri ma'lumot.", show_alert=True)
            return

        if is_ap:
            await groups.allow(chat_id, admin_id)
            wait_hints.reset_chat(chat_id)
            try:
                await bot.send_message(
                    chat_id,
                    f"{admin_display} ruxsat berdilar! Endi men shu guruhda xizmat qilaman",
                )
            except Exception as e:
                log.warning("Tasdiqlash xabari guruhyuborilmadi: %s", e)
            if callback.message:
                try:
                    await callback.message.edit_reply_markup(reply_markup=None)
                except TelegramBadRequest:
                    pass
            await callback.answer("Guruh ruxsatlandi.")
            return

        if is_dn:
            await groups.disallow(chat_id)
            wait_hints.reset_chat(chat_id)
            await callback.answer("Chiqilyapti...")
            try:
                await bot.leave_chat(chat_id)
            except Exception as e:
                log.warning("leave_chat: %s", e)
            if callback.message:
                try:
                    await callback.message.edit_reply_markup(reply_markup=None)
                except TelegramBadRequest:
                    pass
            return

        await callback.answer()

    @dp.message(HasScheduleIntent(), is_admin)
    async def handle_schedule(message: Message) -> None:
        t = message.text or message.caption or ""
        parsed = parse_schedule_command(t)
        if not parsed:
            return
        kind, payload = parsed
        tz_name = os.environ.get("LUNA_TIMEZONE", "Asia/Tashkent")
        if kind == "until":
            assert isinstance(payload, datetime)
            await store.set_window_until(payload)
            local = payload.astimezone(ZoneInfo(tz_name))
            await message.reply(
                _md(
                    f"✅ Faollik: {local.strftime('%Y-%m-%d %H:%M')} gacha belgilandi."
                )
            )
        elif kind == "deactivate":
            await store.deactivate()
            await message.reply(_md("⏸ Luna nofaol holatga o'tkazildi."))
        else:
            await store.activate_open_ended()
            await message.reply(_md("✅ Luna cheksiz (vaqt cheklovisiz) faol."))

    @dp.message(CommandStart(), is_admin)
    async def cmd_start(message: Message) -> None:
        await message.answer(
            _md(
                "Salom, men Luna. Shaxsiy chatda faqat admin bilan ishlayman; "
                "guruhda boshqalar faqat menga reply yoki @username mention orqali. "
                "Whitelist: luna_whitelist help. "
                "/reset yoki /clear — xotirani tozalash. MarkdownV2."
            )
        )

    @dp.message(Command("help"), is_admin)
    async def cmd_help(message: Message) -> None:
        await cmd_start(message)

    @dp.message(Command("status"), is_admin)
    async def cmd_status(message: Message) -> None:
        st = await store.refresh_expiry()
        await message.answer(_md(format_status(st)))

    @dp.message(Command("settings"), is_admin)
    async def cmd_settings(message: Message) -> None:
        st = await store.refresh_expiry()
        await message.answer(
            _md(
                "Sozlamalar:\n"
                f"• Holat: {format_status(st)}\n"
                "• Vaqt zonasi: LUNA_TIMEZONE (.env)\n"
                "• Model: QWEN_MODEL / kalit .env orqali.\n"
                "• MONGO_URL — xotira va ish vaqti."
            )
        )

    @dp.message(Command("reset", "clear"), is_admin)
    async def cmd_reset_memory(message: Message) -> None:
        ck = _memory_key(message)
        await memory.clear_chat(ck)
        await message.reply(_md("Bu chatdagi suhbat xotirasi tozalandi (MongoDB)."))

    @dp.message(is_admin, IsAdminLunaWhitelistCli(admin_id), F.text | F.caption)
    async def admin_luna_whitelist_handler(message: Message, bot: Bot) -> None:
        argv = parse_luna_whitelist_argv(message)
        if not argv:
            return
        out = await execute_luna_whitelist(
            argv, groups=groups, admin_id=admin_id, bot=bot
        )
        await message.reply(_md(out))

    async def _luna_conversation(
        message: Message,
        bot: Bot,
        *,
        apply_group_social_gate: bool = False,
    ) -> None:
        if is_sticker_or_gif_message(message):
            return

        base = (message.text or message.caption or "").strip()
        if not base and message.document:
            base = "Faylni qisqa tahlil qilib ber."
        if not base and not message.document:
            return
        ck = _memory_key(message)
        uid = message.from_user.id if message.from_user else None

        if (
            apply_group_social_gate
            and uid is not None
            and uid != admin_id
        ):
            try:
                tone, warm_reply = await analyze_group_social(
                    qwen_client, qwen_model, base
                )
            except Exception as e:
                log.debug("Guruh ijtimoiy qatordan o'tkazilmadi: %s", e)
                tone, warm_reply = "NEUTRAL", None

            if tone == "FORBIDDEN":
                await _notify_admin_forbidden(bot, admin_id, message)
                return

            if tone == "APPRECIATIVE" and warm_reply:
                out = warm_reply[:4096]
                await _reply_safe_markdown_v2(message, out)
                await memory.append_exchange(ck, base, out)
                await react_positive_warm_random(
                    bot, message.chat.id, message.message_id
                )
                return

        try:
            extra, _had_err = await build_extra_context(bot, message)
            hist = await memory.get_recent_for_llm(ck)
            reply = await ask_luna(
                qwen_client,
                qwen_model,
                base,
                extra_context=extra,
                history=hist,
            )
        except Exception as e:
            log.exception("Luna suhbat xatosi")
            await _reply_safe_markdown_v2(message, f"Texnik xato: {e!s}")
            return

        out = reply[:4096]
        await _reply_safe_markdown_v2(message, out)
        await memory.append_exchange(ck, base, out)
        asyncio.create_task(
            maybe_react_to_user_message(
                bot,
                message.chat.id,
                message.message_id,
                user_text=base,
                reply_text=out,
            )
        )

    @dp.message(_GROUP, GroupLunaConversation(admin_id))
    async def group_luna_chat(message: Message, bot: Bot) -> None:
        await _luna_conversation(message, bot, apply_group_social_gate=True)

    @dp.message(
        _PRIVATE,
        is_admin,
        ExcludeLunaWhitelistCliForAdminChat(admin_id),
        F.text | F.caption | F.document,
    )
    async def private_admin_text(message: Message, bot: Bot) -> None:
        if message.text and looks_like_command(message.text):
            await message.answer(_md("Noma'lum buyruq. /help yoki /status"))
            return
        await _luna_conversation(message, bot)

    try:
        await dp.start_polling(bot)
    finally:
        close_mongo_client(mongo_client)
        try:
            await bot.session.close()
        except Exception as e:
            log.debug("Bot sessiyasi yopilmadi: %s", e)


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()
