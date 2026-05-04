"""
Luna Telegram bot (aiogram 3.x): MongoDB, suhbat xotirasi, Qwen, MarkdownV2.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import sys
from datetime import datetime, timezone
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
from aiogram.filters import CommandStart
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    Chat,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from dotenv import load_dotenv
from openai import OpenAI

from luna_admin_ids import read_admin_ids
from luna_web_profile import get_dynamic_system_append
from filters_access import (
    ExcludeLunaWhitelistCliForAdminChat,
    GroupLunaConversation,
    IsAdmin,
    IsNotAdmin,
    is_sticker_or_gif_message,
    looks_like_command,
)
from luna_db import close_mongo_client, init_mongodb
from luna_format import escape_markdown_v2
from luna_groups import AllowedGroupsStore, GroupWaitHintTracker
from luna_admin_panel import (
    ADMIN_DM_BUTTON_TEXTS,
    BTN_DM_MEMORY,
    BTN_GROUPS,
    BTN_HELP,
    BTN_HOME,
    BTN_SCHEDULE,
    BTN_SETTINGS,
    BTN_STATUS,
    admin_reply_keyboard,
    admin_webapp_url,
    build_admin_commands_panel_plain,
    build_groups_list_keyboard,
    help_dm_plain,
    inline_dm_memory_confirm,
    inline_group_detail,
    inline_group_memory_confirm,
    inline_group_remove_confirm,
    inline_schedule_menu,
    token_to_chat_id,
)
from luna_memory import ChatMemory, chat_memory_key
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
    schedule_preset_until,
)
from luna_whitelist_cmd import parse_luna_whitelist_argv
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


def _memory_key_from_chat(chat: Chat) -> str:
    ct = chat.type
    tval = getattr(ct, "value", str(ct))
    return f"{tval}:{chat.id}"


def _admin_mention_username() -> str:
    return (os.environ.get("LUNA_ADMIN_USERNAME") or "coderceo").lstrip("@")


async def _notify_admin_forbidden(
    bot: Bot,
    admin_ids: frozenset[int],
    message: Message,
) -> None:
    """Guruhda taqiqlangan xabar haqida admin(lar)ni shaxsiy xabar orqali xabardor qiladi."""
    un = _admin_mention_username()
    title = (message.chat.title or "").strip() or str(message.chat.id)
    who = "?"
    if message.from_user:
        if message.from_user.username:
            who = f"@{message.from_user.username}"
        else:
            who = (message.from_user.full_name or "?")[:80]
    text = f"@{un} — taqiqlangan xabar.\n📍 {title}\n👤 {who}"
    for aid in sorted(admin_ids):
        try:
            await bot.send_message(aid, text, disable_web_page_preview=True)
        except Exception as e:
            log.warning("Admin %s ga taqiqlangan xabar haqida yuborilmadi: %s", aid, e)


async def ask_luna(
    client: OpenAI,
    model: str,
    user_text: str,
    extra_context: str = "",
    *,
    history: list[dict[str, str]] | None = None,
    dynamic_append: str = "",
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

    dyn = (dynamic_append or "").strip()
    if dyn:
        messages.append({"role": "system", "content": dyn[:6000]})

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

    admin_ids = read_admin_ids()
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
    log.info(
        "[INFO] LUNA IS AWAKE (admins: %s, display: %s)",
        ",".join(str(x) for x in sorted(admin_ids)),
        admin_display,
    )

    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2),
    )

    async def dm_admins(text: str, **kwargs) -> None:
        for aid in sorted(admin_ids):
            try:
                await bot.send_message(aid, text, **kwargs)
            except Exception as e:
                log.warning("Admin %s ga xabar yuborilmadi: %s", aid, e)

    dp = Dispatcher()
    is_admin = IsAdmin(admin_ids)

    dp.message.middleware(LunaGateMiddleware(admin_ids, store))
    dp.message.middleware(
        GroupWhitelistMiddleware(admin_ids, groups, wait_hint_tracker=wait_hints)
    )
    dp.message.middleware(
        AdminIntentMiddleware(
            admin_ids,
            client=qwen_client,
            model=qwen_model,
            store=store,
            memory=memory,
            groups=groups,
            db=db,
        )
    )

    meta_coll = (
        os.environ.get("MONGO_BOT_META_COLLECTION", "luna_bot_meta").strip()
        or "luna_bot_meta"
    )

    @dp.startup()
    async def _luna_on_startup() -> None:
        async def beat() -> None:
            while True:
                await asyncio.sleep(30)
                if db is None:
                    continue
                try:
                    await db[meta_coll].update_one(
                        {"_id": "singleton"},
                        {"$set": {"last_seen_utc": datetime.now(timezone.utc)}},
                        upsert=True,
                    )
                except Exception:
                    pass

        asyncio.create_task(beat())

        web_url = admin_webapp_url()
        if not web_url:
            log.info(
                "Web panel: LUNA_ADMIN_WEBAPP_URL (https://...) yo'q — "
                "«Web panel» tugmasi chiqmaydi. BotFather → Bot → Domain."
            )
            return
        menu_btn = MenuButtonWebApp(
            text="🌐 Luna panel",
            web_app=WebAppInfo(url=web_url),
        )
        for aid in sorted(admin_ids):
            try:
                await bot.set_chat_menu_button(chat_id=aid, menu_button=menu_btn)
            except TelegramBadRequest as e:
                log.warning("Chat menyusi WebApp (%s): %s", aid, e)
            except Exception as e:
                log.warning("Chat menyusi WebApp (%s): %s", aid, e)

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
            await dm_admins(
                safe_body,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
        except Exception as e:
            log.warning("Adminni yangi guruh haqida xabarlashib bo'lmadi: %s", e)

    @dp.callback_query(F.data.startswith("luna_ap:") | F.data.startswith("luna_dn:"))
    async def on_group_approval_callback(callback: CallbackQuery, bot: Bot) -> None:
        if callback.from_user is None or callback.from_user.id not in admin_ids:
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
            await groups.allow(chat_id, callback.from_user.id)
            wait_hints.reset_chat(chat_id)
            try:
                await bot.send_message(
                    chat_id,
                    f"{admin_display} ruxsat berdilar! Endi men shu guruhda xizmat qilaman.\n"
                    "Boshqaruv (faqat admin): shaxsiy chatda Luna yonidagi tugmalar.",
                    parse_mode=None,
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

    async def _admin_safe_edit(
        query: CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup | None
    ) -> None:
        if query.message:
            try:
                await query.message.edit_text(
                    text,
                    reply_markup=reply_markup,
                    disable_web_page_preview=True,
                    parse_mode=None,
                )
                return
            except TelegramBadRequest:
                pass
        if query.from_user:
            await bot.send_message(
                query.from_user.id,
                text,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
                parse_mode=None,
            )

    @dp.callback_query(F.data == "adm:noop")
    async def admin_cb_noop(query: CallbackQuery) -> None:
        if query.from_user is None or query.from_user.id not in admin_ids:
            await query.answer("Ruxsat yo'q.", show_alert=True)
            return
        await query.answer()

    @dp.callback_query(F.data.startswith("adm:"), F.data != "adm:noop")
    async def on_admin_panel_cb(query: CallbackQuery, bot: Bot) -> None:
        if query.from_user is None or query.from_user.id not in admin_ids:
            await query.answer("Faqat administrator.", show_alert=True)
            return
        uid = query.from_user.id
        d = (query.data or "").strip()
        tz_name = os.environ.get("LUNA_TIMEZONE", "Asia/Tashkent")

        async def ack(msg: str | None = None) -> None:
            await query.answer(msg or "", show_alert=False)

        if d == "adm:root":
            await ack()
            await bot.send_message(
                uid,
                "Boshqaruv: pastdagi tugmalar bilan davom eting.",
                reply_markup=admin_reply_keyboard(),
                disable_web_page_preview=True,
                parse_mode=None,
            )
            return

        if d == "adm:st":
            await ack()
            st = await store.refresh_expiry()
            await bot.send_message(
                uid,
                format_status(st),
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return

        if d == "adm:se":
            await ack()
            st = await store.refresh_expiry()
            body = (
                "Sozlamalar (.env):\n"
                f"• Holat: {format_status(st)}\n"
                "• LUNA_TIMEZONE — vaqt zonasi\n"
                "• QWEN_MODEL / kalit — LLM\n"
                "• MONGO_URL — xotira va ish vaqti\n"
                "• ADMIN_ID — sizning ID\n"
                "• QWEN_REACTION_MODEL — ixtiyoriy"
            )
            await bot.send_message(uid, body, reply_markup=admin_reply_keyboard(), parse_mode=None)
            return

        if d == "adm:hm":
            await ack()
            plain = help_dm_plain(admin_display)
            await bot.send_message(uid, plain, reply_markup=admin_reply_keyboard(), parse_mode=None)
            return

        if d == "adm:mcy":
            await ack("Tozalandi")
            ck = chat_memory_key(
                getattr(ChatType.PRIVATE, "value", "private"), uid
            )
            await memory.clear_chat(ck)
            if query.message:
                try:
                    await query.message.edit_reply_markup(reply_markup=None)
                except TelegramBadRequest:
                    pass
            await bot.send_message(
                uid,
                "Shaxsiy chat xotirasi tozalandi.",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return

        if d == "adm:mcc":
            await ack()
            if query.message:
                try:
                    await query.message.edit_reply_markup(reply_markup=None)
                except TelegramBadRequest:
                    pass
            return

        if d.startswith("adm:sc:"):
            await ack()
            if d == "adm:sc:o":
                await store.activate_open_ended()
                await bot.send_message(
                    uid,
                    "Cheksiz faollik yoqildi.",
                    reply_markup=admin_reply_keyboard(),
                    parse_mode=None,
                )
                return
            if d == "adm:sc:d":
                await store.deactivate()
                await bot.send_message(
                    uid,
                    "Luna nofaol holatga o'tkazildi.",
                    reply_markup=admin_reply_keyboard(),
                    parse_mode=None,
                )
                return
            if d.startswith("adm:sc:u:"):
                raw = d[9:]
                if len(raw) == 4 and raw.isdigit():
                    hh, mm = int(raw[:2]), int(raw[2:])
                    until = schedule_preset_until(hh, mm)
                    if until is None:
                        await bot.send_message(
                            uid, "Vaqt noto'g'ri.", parse_mode=None
                        )
                        return
                    await store.set_window_until(until)
                    local = until.astimezone(ZoneInfo(tz_name))
                    await bot.send_message(
                        uid,
                        f"Faollik {local.strftime('%Y-%m-%d %H:%M')} gacha belgilandi.",
                        reply_markup=admin_reply_keyboard(),
                        parse_mode=None,
                    )
                    return
            await bot.send_message(uid, "Noma'lum jadval amali.", parse_mode=None)
            return

        if d.startswith("adm:gl:"):
            await ack()
            try:
                page = int(d[7:])
            except ValueError:
                page = 0
            rows_raw = await groups.list_all()
            pairs: list[tuple[int, str]] = []
            for r in rows_raw:
                cid = int(r["_id"])
                title = str(cid)
                try:
                    ch = await bot.get_chat(cid)
                    title = (ch.title or str(cid))[:80]
                except Exception:
                    pass
                pairs.append((cid, title))
            pairs.sort(key=lambda x: x[1].lower())
            kb = build_groups_list_keyboard(pairs, page=page)
            await _admin_safe_edit(
                query,
                "👥 Ruxsatli guruhlar. Tanlang yoki forward orqali yangi qo'shing.",
                kb,
            )
            return

        if d == "adm:gfw":
            await ack()
            await bot.send_message(
                uid,
                "Guruhni whitelistga qo'shish: guruhdan istalgan xabarni shu yerga "
                "forward qiling (yoki guruhda «shu guruhda ishla» deb yozing).",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return

        if d.startswith("adm:gd:"):
            await ack()
            tok = d[7:]
            try:
                cid = token_to_chat_id(tok)
            except Exception:
                await query.answer("Noto'g'ri guruh.", show_alert=True)
                return
            ao = await groups.get_admin_only_replies(cid)
            title = str(cid)
            try:
                ch = await bot.get_chat(cid)
                title = (ch.title or str(cid))[:120]
            except Exception:
                pass
            ao_txt = "ha" if ao else "yo'q"
            lines = [f"📌 {title}", f"ID: {cid}", f"Faqat sizga javob: {ao_txt}"]
            await _admin_safe_edit(
                query,
                "\n".join(lines),
                inline_group_detail(cid, ao),
            )
            return

        if d.startswith("adm:gon:"):
            await ack("Yangilandi")
            try:
                cid = token_to_chat_id(d[8:])
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            ok = await groups.set_admin_only_replies(cid, True)
            if not ok:
                await bot.send_message(
                    uid, "Guruh topilmadi.", parse_mode=None
                )
                return
            ao = True
            title = str(cid)
            try:
                ch = await bot.get_chat(cid)
                title = (ch.title or str(cid))[:120]
            except Exception:
                pass
            lines = [f"📌 {title}", f"ID: {cid}", "Faqat sizga javob: ha"]
            await _admin_safe_edit(
                query, "\n".join(lines), inline_group_detail(cid, ao)
            )
            return

        if d.startswith("adm:goff:"):
            await ack("Yangilandi")
            try:
                cid = token_to_chat_id(d[9:])
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            ok = await groups.set_admin_only_replies(cid, False)
            if not ok:
                await bot.send_message(
                    uid, "Guruh topilmadi.", parse_mode=None
                )
                return
            ao = False
            title = str(cid)
            try:
                ch = await bot.get_chat(cid)
                title = (ch.title or str(cid))[:120]
            except Exception:
                pass
            lines = [f"📌 {title}", f"ID: {cid}", "Faqat sizga javob: yo'q"]
            await _admin_safe_edit(
                query, "\n".join(lines), inline_group_detail(cid, ao)
            )
            return

        if d.startswith("adm:gmc:"):
            await ack()
            tok = d[8:]
            try:
                cid = token_to_chat_id(tok)
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            await _admin_safe_edit(
                query,
                "Bu guruhdagi Luna xotirasini tozalashni tasdiqlaysizmi?",
                inline_group_memory_confirm(tok),
            )
            return

        if d.startswith("adm:gmca:"):
            await ack("Tozalandi")
            tok = d[9:]
            try:
                cid = token_to_chat_id(tok)
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            try:
                ch = await bot.get_chat(cid)
                ck = _memory_key_from_chat(ch)
            except Exception:
                ck = f"supergroup:{cid}"
            await memory.clear_chat(ck)
            if query.message:
                try:
                    await query.message.edit_text(
                        f"Guruh xotirasi tozalandi: {cid}",
                        reply_markup=inline_group_detail(
                            cid, await groups.get_admin_only_replies(cid)
                        ),
                        parse_mode=None,
                    )
                except TelegramBadRequest:
                    await bot.send_message(
                        uid,
                        f"Guruh xotirasi tozalandi: {cid}",
                        parse_mode=None,
                    )
            return

        if d.startswith("adm:grm:"):
            await ack()
            tok = d[8:]
            try:
                _ = token_to_chat_id(tok)
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            await _admin_safe_edit(
                query,
                "Guruhni whitelistdan olib tashlashni tasdiqlaysizmi?",
                inline_group_remove_confirm(tok),
            )
            return

        if d.startswith("adm:grmy:"):
            await ack("Olib tashlandi")
            tok = d[9:]
            try:
                cid = token_to_chat_id(tok)
            except Exception:
                await query.answer("Xato", show_alert=True)
                return
            await groups.disallow(cid)
            if query.message:
                try:
                    await query.message.edit_text(
                        f"Guruh {cid} whitelistdan olib tashlandi.",
                        reply_markup=build_groups_list_keyboard([], page=0),
                        parse_mode=None,
                    )
                except TelegramBadRequest:
                    pass
            await bot.send_message(
                uid,
                f"Guruh {cid} whitelistdan olib tashlandi.",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return

        await ack("Noma'lum")

    @dp.message(CommandStart(), _PRIVATE, is_admin)
    async def cmd_start_private(message: Message) -> None:
        web_hint = ""
        if admin_webapp_url():
            web_hint = (
                "Web panel: xabar yozish qatoridagi 📎 yonidagi menyuda «🌐 Luna panel» "
                "yoki pastdagi «🌐 Web panel» tugmasi.\n\n"
            )
        intro = (
            f"Salom, men Luna — {admin_display} bilan shaxsiy chatda ishlayman.\n\n"
            f"{web_hint}"
            "Boshqaruv: pastdagi tugmalar.\n"
            "Guruhda boshqalar menga reply, @username yoki matnda «Luna» deb chaqirib yozadi.\n\n"
            "MarkdownV2 javoblar guruhdan ham ishlashi mumkin."
        )
        await message.answer(
            intro, reply_markup=admin_reply_keyboard(), parse_mode=None
        )

    @dp.message(
        _PRIVATE,
        is_admin,
        F.text.regexp(r"^/(?!start\b)"),
    )
    async def admin_slash_redirect(message: Message) -> None:
        await message.answer(
            "Slash-buyruqlar o'chirilgan. Holat, sozlamalar va boshqalar uchun "
            "pastdagi tugmalardan foydalaning.",
            reply_markup=admin_reply_keyboard(),
            parse_mode=None,
        )

    @dp.message(_PRIVATE, is_admin, F.text.in_(ADMIN_DM_BUTTON_TEXTS))
    async def admin_dm_buttons(message: Message) -> None:
        t = (message.text or "").strip()
        if t == BTN_STATUS:
            st = await store.refresh_expiry()
            await message.answer(format_status(st), reply_markup=admin_reply_keyboard(), parse_mode=None)
            return
        if t == BTN_SETTINGS:
            st = await store.refresh_expiry()
            body = (
                "Sozlamalar (.env):\n"
                f"• Holat: {format_status(st)}\n"
                "• LUNA_TIMEZONE — vaqt zonasi\n"
                "• QWEN_MODEL / kalit — LLM\n"
                "• MONGO_URL — xotira va ish vaqti\n"
                "• ADMIN_ID — administrator\n"
                "• QWEN_REACTION_MODEL — ixtiyoriy"
            )
            await message.answer(body, reply_markup=admin_reply_keyboard(), parse_mode=None)
            return
        if t == BTN_DM_MEMORY:
            await message.answer(
                "Shaxsiy suhbat xotirasini tozalashni tasdiqlaysizmi?",
                reply_markup=inline_dm_memory_confirm(),
                parse_mode=None,
            )
            return
        if t == BTN_GROUPS:
            rows_raw = await groups.list_all()
            pairs: list[tuple[int, str]] = []
            for r in rows_raw:
                cid = int(r["_id"])
                title = str(cid)
                try:
                    ch = await message.bot.get_chat(cid)
                    title = (ch.title or str(cid))[:80]
                except Exception:
                    pass
                pairs.append((cid, title))
            pairs.sort(key=lambda x: x[1].lower())
            await message.answer(
                "👥 Ruxsatli guruhlar. Tanlang:",
                reply_markup=build_groups_list_keyboard(pairs, page=0),
                parse_mode=None,
            )
            return
        if t == BTN_SCHEDULE:
            await message.answer(
                "📅 Faollik rejimi:",
                reply_markup=inline_schedule_menu(),
                parse_mode=None,
            )
            return
        if t == BTN_HELP:
            await message.answer(
                build_admin_commands_panel_plain(admin_display),
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return
        if t == BTN_HOME:
            await message.answer(
                "Boshqaruv menyusi. Savol yoki topshiriq uchun oddiy matn yuboring.",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return

    @dp.message(_PRIVATE, is_admin, F.forward_from_chat.as_("fwd_chat"))
    async def admin_forward_group_whitelist(
        message: Message, fwd_chat: Chat, bot: Bot
    ) -> None:
        if fwd_chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            await message.answer(
                "Faqat guruh yoki superguruh xabarini forward qiling.",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
            return
        await groups.allow(fwd_chat.id, message.from_user.id)
        await message.answer(
            f"Guruh qo'shildi va whitelistga yozildi: {fwd_chat.title or fwd_chat.id}\n"
            f"ID: {fwd_chat.id}",
            reply_markup=admin_reply_keyboard(),
            parse_mode=None,
        )

    @dp.message(_PRIVATE, IsNotAdmin(admin_ids))
    async def private_non_admin_denied(message: Message) -> None:
        await message.answer(
            "Kechirasiz, bu bot bilan shaxsiy chatda faqat administrator ishlashi mumkin. "
            "Sizda ruxsat yo'q.",
            parse_mode=None,
        )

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
            and uid not in admin_ids
        ):
            try:
                tone, warm_reply = await analyze_group_social(
                    qwen_client, qwen_model, base
                )
            except Exception as e:
                log.debug("Guruh ijtimoiy qatordan o'tkazilmadi: %s", e)
                tone, warm_reply = "NEUTRAL", None

            if tone == "FORBIDDEN":
                await _notify_admin_forbidden(bot, admin_ids, message)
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
            dyn = await get_dynamic_system_append(db)
            extra, _had_err = await build_extra_context(bot, message)
            hist = await memory.get_recent_for_llm(ck)
            reply = await ask_luna(
                qwen_client,
                qwen_model,
                base,
                extra_context=extra,
                history=hist,
                dynamic_append=dyn,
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
                react_client=qwen_client,
                react_model=qwen_model,
            )
        )

    @dp.message(_GROUP, GroupLunaConversation(admin_ids, groups))
    async def group_luna_chat(message: Message, bot: Bot) -> None:
        await _luna_conversation(message, bot, apply_group_social_gate=True)

    @dp.message(
        _PRIVATE,
        is_admin,
        ExcludeLunaWhitelistCliForAdminChat(admin_ids),
        F.text | F.caption | F.document,
    )
    async def private_admin_text(message: Message, bot: Bot) -> None:
        if message.text and looks_like_command(message.text):
            await message.answer(
                "Slash-buyruqlar o'chirilgan. Boshqaruv uchun pastdagi tugmalardan "
                "foydalaning (🏠 Boshqaruv, 📊 Holat, …).",
                reply_markup=admin_reply_keyboard(),
                parse_mode=None,
            )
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
