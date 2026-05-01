"""Admin uchun buyruqlar ro'yxati (SHOW_COMMANDS)."""

from __future__ import annotations

from luna_prompt import LUNA_OFFICIAL_SELF_QUOTE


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


def build_admin_commands_panel_plain(admin_display_name: str) -> str:
    """MarkdownV2 dan oldin — toza matn (fallback uchun ham)."""
    name = (admin_display_name or "Abdulaziz").strip() or "Abdulaziz"
    return (
        f"{LUNA_OFFICIAL_SELF_QUOTE}\n\n"
        "📋 Whitelist: luna_whitelist help (list / add / remove / note).\n\n"
        "🚀 Guruh: 'Shu guruhda ishla' (ruxsat). Bot guruhdan matn buyrug'i bilan avtomatik chiqmaydi.\n\n"
        "🧹 Xotira: 'Xotirani tozala', 'Hamma narsani unut'.\n\n"
        "🕒 Ish vaqti: 'Soat 18:00 gacha ishla', 'Cheksiz ishla'.\n\n"
        "📰 Yangiliklar: 'Kun.uz dan oxirgi 2 ta yangilikni tahlil qil'.\n\n"
        "⚙️ Holat: 'Holating qanday?'.\n\n"
        f"{name}, sizga yana qanday yordam bera olaman?"
    )
