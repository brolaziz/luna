"""Admin: `luna_whitelist` matn buyrug'i (CRUD). Faqat parse va bajarish — handler bot.py da."""

from __future__ import annotations

import re
import shlex
from typing import TYPE_CHECKING, Any

from aiogram.types import Message

if TYPE_CHECKING:
    from aiogram import Bot

_HELP = (
    "luna_whitelist — guruh whitelist (faqat admin)\n\n"
    "• luna_whitelist help — yordam\n"
    "• luna_whitelist list — ruxsatli guruhlar ro'yxati\n"
    "• luna_whitelist add <chat_id> — whitelistga qo'shish\n"
    "• luna_whitelist remove <chat_id> — whitelistdan olib tashlash\n"
    "• luna_whitelist note <chat_id> <matn> — yozuvni yangilash (edit)\n"
    "• luna_whitelist admin_only on <chat_id> — guruhdan faqat sizga javob\n"
    "• luna_whitelist admin_only off <chat_id> — hammaga (reply/mention qoidasi)\n"
)


def parse_luna_whitelist_argv(message: Message) -> list[str] | None:
    """Xabar `luna_whitelist ...` bo'lsa argv ro'yxati, aks holda None."""
    raw = (message.text or message.caption or "").strip()
    if not re.match(r"(?is)^luna_whitelist(?:\s|$)", raw):
        return None
    m = re.match(r"(?is)^luna_whitelist\s*", raw)
    assert m is not None
    rest = raw[m.end() :].strip()
    if not rest:
        return ["help"]
    try:
        return shlex.split(rest)
    except ValueError:
        return rest.split()


def _parse_chat_id(s: str) -> int | None:
    t = s.strip()
    if not t.lstrip("-").isdigit():
        return None
    try:
        return int(t)
    except ValueError:
        return None


async def execute_luna_whitelist(
    argv: list[str],
    *,
    groups: Any,
    admin_id: int,
    bot: "Bot",
) -> str:
    cmd = (argv[0] or "").lower()
    if cmd in ("help", "?", "-h", "--help"):
        return _HELP

    if cmd == "list":
        rows = await groups.list_all()
        if not rows:
            return "Whitelist bo'sh."
        ids = [int(r["_id"]) for r in rows]
        titles: dict[int, str] = {}
        for cid in ids[:40]:
            try:
                ch = await bot.get_chat(cid)
                titles[cid] = (ch.title or str(cid))[:100]
            except Exception:
                titles[cid] = "?"
        lines: list[str] = [f"Jami: {len(rows)} ta guruh."]
        for r in rows:
            cid = int(r["_id"])
            title = titles.get(cid, "?")
            note = (r.get("note") or "").strip()
            at = r.get("allowed_at")
            at_s = at.isoformat()[:19] if hasattr(at, "isoformat") else str(at or "")
            extra = f" | izoh: {note}" if note else ""
            ao = bool(r.get("admin_only_replies"))
            ao_s = " | faqat-admin: yoq" if ao else ""
            lines.append(f"• {cid} — {title}{extra}{ao_s}\n  (allowed_at: {at_s})")
        return "\n".join(lines)

    if cmd == "add":
        if len(argv) < 2:
            return "Foydalanish: luna_whitelist add <chat_id>"
        cid = _parse_chat_id(argv[1])
        if cid is None:
            return "chat_id butun son bo'lishi kerak."
        await groups.allow(cid, admin_id)
        return f"Qo'shildi: {cid}"

    if cmd in ("remove", "delete", "del"):
        if len(argv) < 2:
            return "Foydalanish: luna_whitelist remove <chat_id>"
        cid = _parse_chat_id(argv[1])
        if cid is None:
            return "chat_id butun son bo'lishi kerak."
        await groups.disallow(cid)
        return f"Olib tashlandi: {cid}"

    if cmd in ("note", "set_note", "edit"):
        if len(argv) < 3:
            return "Foydalanish: luna_whitelist note <chat_id> <matn>"
        cid = _parse_chat_id(argv[1])
        if cid is None:
            return "chat_id butun son bo'lishi kerak."
        note = " ".join(argv[2:]).strip()
        if not note:
            return "Izoh bo'sh bo'lmasligi kerak."
        ok = await groups.set_note(cid, note)
        if not ok:
            return f"{cid} whitelistda topilmadi — avval add qiling."
        return f"Yangilandi: {cid}\nIzoh: {note[:500]}"

    if cmd in ("admin_only", "adminonly", "faqat_admin"):
        if len(argv) < 3:
            return (
                "Foydalanish: luna_whitelist admin_only on|off <chat_id>\n"
                "on: guruhdan faqat siz yozganingizda javob beradi (boshqalar emas).\n"
                "off: avvalgidek — reply yoki @mention bilan hammaga."
            )
        sub = (argv[1] or "").lower()
        cid = _parse_chat_id(argv[2])
        if cid is None:
            return "chat_id butun son bo'lishi kerak."
        if sub in ("on", "1", "true", "yes", "yoq", "yoqish"):
            ok = await groups.set_admin_only_replies(cid, True)
        elif sub in ("off", "0", "false", "no", "o'chir", "ochirish"):
            ok = await groups.set_admin_only_replies(cid, False)
        else:
            return "Ikkinchi so'z: on yoki off bo'lishi kerak."
        if not ok:
            return f"{cid} whitelistda topilmadi — avval luna_whitelist add qiling."
        if sub in ("on", "1", "true", "yes", "yoq", "yoqish"):
            return f"✅ {cid}: guruhdan endi faqat sizga javob beraman (boshqalar emas)."
        return f"✅ {cid}: admin-only o'chirildi — hammaga reply/mention bo'yicha ishlayman."

    return f"Noma'lum buyruq: {cmd}\n\n" + _HELP
