"""Admin boshqaruvi: DM tugmalar, callback_data yordamchilari, yordam matni."""

from __future__ import annotations

import base64
import os
import re

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from luna_prompt import LUNA_OFFICIAL_SELF_QUOTE


def admin_webapp_url() -> str | None:
    """
    Telegram Web App faqat https URL bilan ishlaydi.
    .env: LUNA_ADMIN_WEBAPP_URL=https://...
    """
    u = (os.environ.get("LUNA_ADMIN_WEBAPP_URL") or "").strip()
    if u.startswith("https://"):
        return u
    return None


# --- Shaxsiy chat tugmalari (matn bilan) ---
BTN_HOME = "🏠 Boshqaruv"
BTN_STATUS = "📊 Holat"
BTN_SETTINGS = "⚙️ Sozlamalar"
BTN_DM_MEMORY = "🧹 Shaxsiy xotira"
BTN_GROUPS = "👥 Guruhlar"
BTN_SCHEDULE = "📅 Faollik"
BTN_HELP = "❓ Yordam"

ADMIN_DM_BUTTON_TEXTS: frozenset[str] = frozenset(
    {
        BTN_HOME,
        BTN_STATUS,
        BTN_SETTINGS,
        BTN_DM_MEMORY,
        BTN_GROUPS,
        BTN_SCHEDULE,
        BTN_HELP,
    }
)


def is_admin_dm_control_text(text: str | None) -> bool:
    t = (text or "").strip()
    return t in ADMIN_DM_BUTTON_TEXTS


def regex_triggers_show_commands(text: str) -> bool:
    """LLM kutmasdan tezkor aniqlash."""
    t = (text or "").lower()
    for n in (
        "nimalar qila olasan",
        "buyruqlar ro'yxati",
        "buyruqlar roʻyxati",
        "admin buyruqlari",
        "qanday boshqaraman",
        "buyruqlarni ko'rsat",
        "buyruqlarni koʻrsat",
        "buyruqlarni korsat",
    ):
        if n in t:
            return True
    return False


def chat_id_to_token(chat_id: int) -> str:
    """callback_data uchun chat_id (manfiy sonlar) xavfsiz token."""
    raw = str(chat_id).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def token_to_chat_id(token: str) -> int:
    t = (token or "").strip()
    if not re.match(r"^[A-Za-z0-9_-]+$", t):
        raise ValueError("token")
    pad = "=" * ((4 - len(t) % 4) % 4)
    b = base64.urlsafe_b64decode((t + pad).encode("ascii"))
    return int(b.decode("ascii"))


def admin_reply_keyboard() -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    web_url = admin_webapp_url()
    if web_url:
        rows.append(
            [KeyboardButton(text="🌐 Web panel", web_app=WebAppInfo(url=web_url))]
        )
    rows.extend(
        [
            [KeyboardButton(text=BTN_STATUS), KeyboardButton(text=BTN_SETTINGS)],
            [KeyboardButton(text=BTN_DM_MEMORY), KeyboardButton(text=BTN_GROUPS)],
            [KeyboardButton(text=BTN_SCHEDULE), KeyboardButton(text=BTN_HELP)],
            [KeyboardButton(text=BTN_HOME)],
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        selective=False,
        is_persistent=True,
    )


def inline_dm_memory_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Ha, tozalash", callback_data="adm:mcy"),
                InlineKeyboardButton(text="❌ Bekor", callback_data="adm:mcc"),
            ],
        ]
    )


def inline_schedule_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="♾ Cheksiz faol", callback_data="adm:sc:o"
                ),
                InlineKeyboardButton(text="⏸ Nofaol", callback_data="adm:sc:d"),
            ],
            [
                InlineKeyboardButton(text="🕕 18:00 gacha", callback_data="adm:sc:u:1800"),
                InlineKeyboardButton(text="🕘 21:00 gacha", callback_data="adm:sc:u:2100"),
            ],
            [
                InlineKeyboardButton(text="🌅 09:00 gacha", callback_data="adm:sc:u:0900"),
                InlineKeyboardButton(text="🌆 23:30 gacha", callback_data="adm:sc:u:2330"),
            ],
        ]
    )


def inline_group_detail(chat_id: int, _admin_only: bool) -> InlineKeyboardMarkup:
    tok = chat_id_to_token(chat_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔒 Faqat menga",
                    callback_data=f"adm:gon:{tok}",
                ),
                InlineKeyboardButton(
                    text="🌐 Hammaga",
                    callback_data=f"adm:goff:{tok}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🧹 Guruh xotirasi",
                    callback_data=f"adm:gmc:{tok}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Whitelistdan olib tashlash",
                    callback_data=f"adm:grm:{tok}",
                ),
            ],
            [InlineKeyboardButton(text="⬅ Orqaga", callback_data="adm:gl:0")],
        ]
    )


def inline_group_remove_confirm(tok: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Ha, olib tashlash",
                    callback_data=f"adm:grmy:{tok}",
                ),
                InlineKeyboardButton(text="❌ Bekor", callback_data=f"adm:gd:{tok}"),
            ],
        ]
    )


def inline_group_memory_confirm(tok: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Ha, tozalash",
                    callback_data=f"adm:gmca:{tok}",
                ),
                InlineKeyboardButton(text="❌ Bekor", callback_data=f"adm:gd:{tok}"),
            ],
        ]
    )


def build_groups_list_keyboard(
    rows: list[tuple[int, str]],
    *,
    page: int = 0,
    page_size: int = 8,
) -> InlineKeyboardMarkup:
    """rows: (chat_id, title)."""
    if not rows:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅ Boshqaruv", callback_data="adm:root")],
            ]
        )
    n = len(rows)
    pages = max(1, (n + page_size - 1) // page_size)
    pi = max(0, min(page, pages - 1))
    start = pi * page_size
    chunk = rows[start : start + page_size]
    kb: list[list[InlineKeyboardButton]] = []
    for cid, title in chunk:
        tok = chat_id_to_token(cid)
        label = (title or str(cid))[:32]
        kb.append(
            [
                InlineKeyboardButton(
                    text=f"📌 {label}",
                    callback_data=f"adm:gd:{tok}",
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if pi > 0:
        nav.append(
            InlineKeyboardButton(text="◀", callback_data=f"adm:gl:{pi - 1}")
        )
    nav.append(
        InlineKeyboardButton(text=f"{pi + 1}/{pages}", callback_data="adm:noop")
    )
    if pi < pages - 1:
        nav.append(
            InlineKeyboardButton(text="▶", callback_data=f"adm:gl:{pi + 1}")
        )
    kb.append(nav)
    kb.append(
        [
            InlineKeyboardButton(
                text="➕ Forward orqali qo'shish",
                callback_data="adm:gfw",
            )
        ]
    )
    kb.append([InlineKeyboardButton(text="⬅ Boshqaruv", callback_data="adm:root")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def build_admin_commands_panel_plain(admin_display_name: str) -> str:
    """SHOW_COMMANDS / yordam — toza matn."""
    name = (admin_display_name or "Abdulaziz").strip() or "Abdulaziz"
    return (
        f"{LUNA_OFFICIAL_SELF_QUOTE}\n\n"
        "Boshqaruv shaxsiy chatda pastdagi tugmalar bilan:\n"
        "📊 Holat, ⚙️ Sozlamalar, 🧹 Shaxsiy xotira, 👥 Guruhlar, 📅 Faollik, ❓ Yordam.\n"
        "🌐 Web panel — agar .env da LUNA_ADMIN_WEBAPP_URL (https) bo'lsa, shu tugma orqali.\n\n"
        "👥 Guruhlar: whitelist, faqat sizga javob, guruh xotirasini tozalash.\n"
        "Guruhni qo'shish: guruhdan xabarni shu yerga forward qiling.\n\n"
        "Guruhda boshqalar botga reply, @username yoki matnda «Luna» deb chaqirib yozadi; "
        "«Faqat menga» rejimida esa faqat siz yozsangiz javob beraman.\n\n"
        "🚀 Guruhdan «shu guruhda ishla» kabi tabiiy gaplar ham ishlashi mumkin.\n\n"
        f"{name}, yana savol bo'lsa yozing."
    )


def help_dm_plain(admin_display_name: str) -> str:
    return build_admin_commands_panel_plain(admin_display_name)
