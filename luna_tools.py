"""
Vositalar: veb-tahlil (URL yuklash), fayl (PDF PyMuPDF), aqlli reaksiya.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
from io import BytesIO
import json
import os
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlparse

import aiohttp

if TYPE_CHECKING:
    from aiogram import Bot
    from aiogram.types import Document, Message

from luna_prompts import REACTION_EMOJI_SYSTEM

log = logging.getLogger(__name__)

# Telegram Bot API qabul qiladigan reaksiyalar (to'liq ro'yxatdan tanlash)
SUPPORTED_REACTIONS: frozenset[str] = frozenset(
    {
        "👍",
        "👎",
        "❤",
        "🔥",
        "🥰",
        "👏",
        "😁",
        "🤔",
        "🤯",
        "😱",
        "🤬",
        "😢",
        "🎉",
        "🤩",
        "🤮",
        "💩",
        "🙏",
        "👌",
        "🕊",
        "🤡",
        "🥱",
        "🥴",
        "😍",
        "🐳",
        "❤‍🔥",
        "🌚",
        "🌭",
        "💯",
        "🤣",
        "⚡",
        "🍌",
        "🏆",
        "💔",
        "🤨",
        "😐",
        "🍓",
        "🍾",
        "💋",
        "🖕",
        "😈",
        "😴",
        "😭",
        "🤓",
        "👻",
        "👨‍💻",
        "👀",
        "🎃",
        "🙈",
        "😇",
        "😨",
        "🤝",
        "✍",
        "🤗",
        "🫡",
        "🎅",
        "🎄",
        "☃",
        "💅",
        "🤪",
        "🗿",
        "🆒",
        "💘",
        "🙉",
        "🦄",
        "😘",
        "💊",
        "🙊",
        "😎",
        "✨",
        "🚀",
        "🙌",
        "😂",
        "👾",
        "🤷‍♂",
        "🤷",
        "🤷‍♀",
        "😡",
    }
)

# Pozitiv / kulgili tanlov (Telegram API bilan kesishadi)
SMART_REACTION_POOL: tuple[str, ...] = ("🔥", "🥰", "😂", "✨", "🚀", "🙌", "😎")

_REACTION_POOL: tuple[str, ...] = tuple(
    e for e in SMART_REACTION_POOL if e in SUPPORTED_REACTIONS
) or ("👍",)

_REACT_PROBABILITY = 0.40

_PRAISE = re.compile(
    r"(?i)(rahmat|zo['\u2019]?r|ajoyib|super|chiroyli|yaxshi|perfect|great|love)",
)
_LAUGH = re.compile(r"(?i)(😂|🤣|lol|haha|kulgili|ha\s*ha)")
_EXCITE = re.compile(r"(?i)(🔥|amazing|incredible|wow|ajoyib\s*!)")
_POSITIVE_SOCIAL = re.compile(
    r"(?i)(minnatdor|rahmat\s*sizga|yaxshi\s*ko'raman|sevaman|tabrik|a'lo|ajoyib\s*odamsiz|"
    r"siz\s*zo'r|siz\s*zor|men\s*sizni\s*yaxshi)",
)

# Minnatdorlik / ijobiy — tasodifiy iliq reaksiya (Telegram to'plami bilan kesishadi)
WARM_POSITIVE_REACTION_POOL: tuple[str, ...] = tuple(
    e
    for e in ("❤", "🥰", "🔥", "✨", "⚡", "🚀")
    if e in SUPPORTED_REACTIONS
) or ("🥰", "👍")


def user_message_suggests_positive_react(user_text: str) -> bool:
    """Ijobiy / minnatdorlik alomatlari."""
    u = user_text or ""
    if _PRAISE.search(u) or _POSITIVE_SOCIAL.search(u):
        return True
    return False


def _emoji_list_for_prompt() -> str:
    return " ".join(sorted(SUPPORTED_REACTIONS))


def _extract_reaction_json(raw: str) -> dict[str, Any]:
    t = (raw or "").strip()
    if "```" in t:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", t, re.I)
        if m:
            t = m.group(1).strip()
    return json.loads(t)


async def choose_contextual_reaction_emoji(
    client: Any,
    model: str,
    user_text: str,
    reply_text: str,
) -> str | None:
    """Qwen: foydalanuvchi + javob bo'yicha bitta ruxsat etilgan emoji."""
    mdl = os.environ.get("QWEN_REACTION_MODEL") or model
    u = (user_text or "").strip()[:2400]
    r = (reply_text or "").strip()[:2400]
    if len(u) < 1 and len(r) < 1:
        return None
    system = REACTION_EMOJI_SYSTEM.format(emoji_list=_emoji_list_for_prompt())
    loop = asyncio.get_running_loop()

    def _call() -> str:
        resp = client.chat.completions.create(
            model=mdl,
            messages=[
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": f"User message:\n{u}\n\nBot reply:\n{r}",
                },
            ],
            max_tokens=40,
            temperature=0.25,
        )
        return (resp.choices[0].message.content or "").strip()

    try:
        raw = await loop.run_in_executor(None, _call)
        data = _extract_reaction_json(raw)
        em = data.get("emoji")
        if not isinstance(em, str):
            return None
        em = em.replace("️", "").strip()
        if em in SUPPORTED_REACTIONS:
            return em
        return None
    except Exception as e:
        log.debug("Reaksiya LLM: %s", e)
        return None


def _pick_reaction_emoji(user_text: str, reply_text: str) -> str:
    u, r = user_text or "", reply_text or ""
    combined = f"{u}\n{r}"
    if _LAUGH.search(combined) or "😂" in u or "🤣" in u:
        return "😂" if "😂" in _REACTION_POOL else _REACTION_POOL[0]
    if _PRAISE.search(combined):
        pick = "🥰"
        return pick if pick in _REACTION_POOL else _REACTION_POOL[0]
    if _EXCITE.search(r) or "🔥" in r:
        pick = "🔥"
        return pick if pick in _REACTION_POOL else _REACTION_POOL[0]
    if re.search(r"(?i)(rocket|uchish|bosqich|deploy)", r):
        pick = "🚀"
        return pick if pick in _REACTION_POOL else _REACTION_POOL[0]
    if re.search(r"(?i)(cool|zor|perfect|😎)", r):
        pick = "😎"
        return pick if pick in _REACTION_POOL else _REACTION_POOL[0]
    return random.choice(_REACTION_POOL)


async def react_positive_warm_random(
    bot: Bot, chat_id: int, message_id: int
) -> None:
    """APPRECIATIVE / ijobiy yo'l: majburiy tasodifiy iliq emoji."""
    emoji = random.choice(WARM_POSITIVE_REACTION_POOL)
    await react_to_user_message(bot, chat_id, message_id, emoji)


async def maybe_react_to_user_message(
    bot: Bot,
    chat_id: int,
    message_id: int,
    *,
    user_text: str,
    reply_text: str,
    force_positive_react: bool = False,
    react_client: Any | None = None,
    react_model: str | None = None,
) -> None:
    """
    Ijobiy / minnatdorlik: majburiy iliq hovuzdan tasodifiy.
    Boshqa holat: ~40% ehtimollik; emoji kontekst uchun LLM (xato bo'lsa regex+tasodifiy).
    """
    if force_positive_react or user_message_suggests_positive_react(user_text):
        await react_positive_warm_random(bot, chat_id, message_id)
        return
    if random.random() > _REACT_PROBABILITY:
        return
    emoji: str | None = None
    if react_client is not None and react_model:
        emoji = await choose_contextual_reaction_emoji(
            react_client, react_model, user_text, reply_text
        )
    if not emoji:
        emoji = _pick_reaction_emoji(user_text, reply_text)
    await react_to_user_message(bot, chat_id, message_id, emoji)


async def react_to_user_message(
    bot: Bot, chat_id: int, message_id: int, emoji: str = "👍"
) -> None:
    emoji = emoji.replace("️", "")
    if emoji not in SUPPORTED_REACTIONS:
        return
    setter = getattr(bot, "set_message_reaction", None)
    if setter is None:
        return
    try:
        from aiogram.types import ReactionTypeEmoji

        await setter(
            chat_id=chat_id,
            message_id=message_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
        )
    except Exception as e:
        log.debug("Reaksiya qo'yilmadi: %s", e)


_URL_RE = re.compile(r"https?://[^\s<>\")]+", re.IGNORECASE)
_WANTS_DIGEST = re.compile(
    r"(?i)(oxirgi|so['\u2019]?nggi|songgi|last|yangilik|post|maqola|xabar|tahlil)",
)
_MAX_FETCH = 200_000
_MAX_HTML_FOR_LINKS = 800_000
_MAX_TEXT_FILE = 120_000
_MAX_PDF_BYTES = 12 * 1024 * 1024
_MAX_PLAIN_BYTES = 2 * 1024 * 1024

MANBA_TEXNIK_XATO_UZ = (
    "Abdulaziz, bu manbani o'qishda biroz texnik qiyinchilik bo'ldi, "
    "lekin hozir boshqa yo'lini ko'raman..."
)

# LLM ga: internet bahonasiz, samimiy foydalanuvchi javobi
CONTEXT_SOFT_FAILURE_FOR_MODEL = (
    "\n\n[Tizim eslatmasi: Veb-sahifani to'liq yuklab bo'lmadi. "
    "\"Internetga ulana olmayman\", \"onlayn o'qiy olmayman\" yoki HTTP kod yozma. "
    "Agar foydalanuvchi Abdulaziz bo'lsa, taxminan shunday ayting: hozirgi paytda "
    "saytga ulanishda texnik uzilish bo'ldi (masalan 403 yoki vaqt tugashi); "
    "sayt bot so'rovlarini vaqtincha cheklagan bo'lishi mumkin. Birozdan so'ng "
    "qayta urinib ko'ramizmi? Boshqa manba yoki matn bersa, shu bo'yicha yordam ber.]"
)


def _is_error_snippet(s: str) -> bool:
    t = (s or "").strip()
    return bool(
        t.startswith("[URL ")
        or t.startswith("[URL xatosi")
        or t.startswith("[PDF")
        or t.startswith("[Fayl")
        or "yuklab bo'lmadi" in t
        or "juda katta" in t
        or "o'qib bo'lmagan" in t
    )


def _extract_pdf_text_sync(data: bytes) -> str:
    """Barcha sahifalarni matn sifatida birlashtiradi (faqat chiqarilgan matn)."""
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        n = doc.page_count
        chunks: list[str] = []
        for i in range(n):
            page = doc.load_page(i)
            raw = (page.get_text("text") or page.get_text() or "").strip()
            if raw:
                chunks.append(f"--- Sahifa {i + 1}/{n} ---\n{raw}")
    finally:
        doc.close()
    text = "\n\n".join(chunks).strip()
    return text[:12_000]


async def fetch_url_html_raw(url: str, timeout: float = 18.0) -> str:
    """HTML (faqat havola ajratish uchun)."""
    try:
        async with aiohttp.ClientSession(
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (compatible; LunaBot/1.0; +https://t.me) "
                    "AppleWebKit/537.36 (KHTML, like Gecko)"
                ),
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "uz,en;q=0.9",
            }
        ) as session:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=timeout), allow_redirects=True
            ) as resp:
                if resp.status >= 400:
                    return ""
                raw = await resp.read()
                if len(raw) > _MAX_HTML_FOR_LINKS:
                    raw = raw[:_MAX_HTML_FOR_LINKS]
                return raw.decode("utf-8", errors="replace")
    except Exception as e:
        log.debug("HTML yuklash %s: %s", url, e)
        return ""


def _infer_article_count(text: str) -> int:
    tl = (text or "").lower()
    m = re.search(
        r"(?:oxirgi|so['\u2019]?nggi|songgi|last)\s*(\d{1,2})(?:\s*ta\b|\b)",
        tl,
    )
    if m:
        return max(1, min(int(m.group(1)), 5))
    if re.search(r"\b2\s*ta\b", tl) or "ikki" in tl:
        return 2
    if re.search(r"\b3\s*ta\b", tl) or "uch" in tl:
        return 3
    return 2


def _news_site_seed(text: str) -> tuple[str, str] | None:
    """(bosh sahifa URL, host) — faqat noma'lum yangilik domenlari."""
    low = (text or "").lower()
    compact = re.sub(r"\s+", "", low)
    if (
        "kun.uz" in compact
        or re.search(r"kun\s*\.\s*uz", low)
        or re.search(r"\bkun\s+uz\b", low)
    ):
        return ("https://kun.uz/", "kun.uz")
    if "ku.uz" in compact or re.search(r"ku\s*\.\s*uz", low):
        return ("https://ku.uz/", "ku.uz")
    return None


def _urls_look_like_articles(urls: list[str]) -> bool:
    """To'g'ridan-to'g'ri maqola havolasi berilganmi (bosh sahifa emas)."""
    from urllib.parse import urlparse

    for u in urls:
        p = urlparse(u)
        segs = [s for s in (p.path or "").split("/") if s]
        if len(segs) >= 2:
            return True
    return False


def _wants_news_digest(text: str) -> bool:
    t = text or ""
    if not _WANTS_DIGEST.search(t):
        return False
    return _news_site_seed(t) is not None


def regex_triggers_kun_ku_fetch(user_text: str) -> bool:
    """
    LLM ga tayanmasdan: matnda kun.uz / ku.uz (yoki seed parser bilan mos) bo'lsa,
    yangilik yig'ish majburiy.
    """
    ut = user_text or ""
    low = ut.lower()
    if "kun.uz" in low or "ku.uz" in low:
        return True
    return _news_site_seed(ut) is not None


def _extract_article_links(html: str, host: str, limit: int) -> list[str]:
    """HTML dan bir xil hostdagi ichki maqola havolalari."""
    from urllib.parse import urljoin, urlparse

    hrefs = re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html, flags=re.I)
    host_clean = host.replace("www.", "")
    seen: set[str] = set()
    out: list[str] = []
    for h in hrefs:
        h = (h or "").strip()
        if not h or h.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        full = urljoin(f"https://{host_clean}/", h)
        p = urlparse(full)
        net = (p.netloc or "").lower().replace("www.", "")
        if net != host_clean:
            continue
        path = p.path or ""
        pl = path.lower()
        if any(
            x in pl
            for x in (
                "/tag/",
                "/category/",
                "/search",
                "/login",
                "/register",
                "/rss",
                "/api/",
            )
        ):
            continue
        segs = [s for s in path.split("/") if s]
        if len(segs) < 2:
            continue
        if full in seen:
            continue
        seen.add(full)
        out.append(full)
        if len(out) >= limit * 4:
            break
    return out[:limit]


def extract_http_urls(text: str, max_n: int = 12) -> list[str]:
    """Universal: faqat http:// yoki https:// bilan boshlangan havolalar."""
    out: list[str] = []
    seen: set[str] = set()
    for u in _URL_RE.findall(text or ""):
        u = u.split("?")[0].rstrip(".,;)]")
        if not (u.startswith("http://") or u.startswith("https://")):
            continue
        if u not in seen:
            seen.add(u)
            out.append(u)
        if len(out) >= max_n:
            break
    return out


def _normalize_explicit_urls(text: str) -> list[str]:
    """Eski nom (ichki chaqiruvlar uchun)."""
    return extract_http_urls(text)


async def fetch_url_text(url: str, timeout: float = 12.0) -> str:
    try:
        async with aiohttp.ClientSession(
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "uz,ru,en;q=0.9",
            }
        ) as session:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=timeout), allow_redirects=True
            ) as resp:
                if resp.status >= 400:
                    return f"[URL {resp.status}]"
                raw = await resp.read()
                if len(raw) > _MAX_FETCH:
                    raw = raw[:_MAX_FETCH]
                text = raw.decode("utf-8", errors="replace")
    except Exception as e:
        log.debug("URL yuklash xatosi %s: %s", url, e)
        return f"[URL xatosi: {e!s}]"

    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:12_000]


def _is_youtube_url(url: str) -> bool:
    low = (url or "").lower()
    return "youtube.com" in low or "youtu.be" in low


async def _fetch_youtube_info(url: str, timeout: float = 10.0) -> str | None:
    """oEmbed orqali sarlavha va muallif."""
    try:
        oembed = (
            "https://www.youtube.com/oembed?url="
            + quote(url, safe="")
            + "&format=json"
        )
        async with aiohttp.ClientSession(
            headers={"User-Agent": "Mozilla/5.0 (compatible; LunaBot/1.0)"}
        ) as session:
            async with session.get(
                oembed, timeout=aiohttp.ClientTimeout(total=timeout)
            ) as resp:
                if resp.status != 200:
                    return None
                j = await resp.json()
        title = (j.get("title") or "").strip()
        author = (j.get("author_name") or "").strip()
        if not title and not author:
            return None
        return f"YouTube (oEmbed)\nSarlavha: {title}\nMuallif: {author}"
    except Exception as e:
        log.debug("YouTube oEmbed %s: %s", url, e)
        return None


async def fetch_web_content(url: str, timeout: float = 15.0) -> str:
    """
    Har qanday URL uchun asosiy matn yoki YouTube uchun sarlavha/muallif.
    """
    if _is_youtube_url(url):
        yt = await _fetch_youtube_info(url, timeout=timeout)
        if yt:
            return yt
    return await fetch_url_text(url, timeout=timeout)


async def _digest_from_seed(
    seed: tuple[str, str],
    ut: str,
    max_urls: int,
) -> tuple[str, bool]:
    """
    kun.uz / ku.uz bosh sahifasidan maqola havolalari orqali matn yig'ish.
    Qaytaradi: (kontekst, yuklashda muammo bo'lganmi).
    """
    seed_url, host = seed
    n = _infer_article_count(ut)
    had_error = False
    html = await fetch_url_html_raw(seed_url)
    links: list[str] = []
    if html:
        links = _extract_article_links(html, host, limit=max(n, 2))
    if not links:
        body = await fetch_url_text(seed_url)
        if _is_error_snippet(body) or body.startswith("[URL"):
            had_error = True
        return (
            (
                f"--- {seed_url} (bosh sahifa; alohida maqola havolalari aniqlanmadi) ---\n"
                f"{body}"
            ),
            had_error,
        )
    chunks: list[str] = []
    for link in links[:n]:
        body = await fetch_url_text(link)
        if _is_error_snippet(body) or (body.startswith("[URL") and "xatosi" in body):
            had_error = True
        chunks.append(f"--- {link} ---\n{body}")
    header = (
        f"[So'rov bo'yicha {host} dan tanlangan oxirgi {min(n, len(links))} ta "
        f"maqola matni (bosh sahifa havolalari orqali)]\n\n"
    )
    return header + "\n\n".join(chunks), had_error


async def fetch_kun_uz_news(user_text: str, max_urls: int = 3) -> tuple[str, bool]:
    """
    Regex-first: matnda kun.uz / ku.uz bo'lsa Qwen so'ramasdan majburiy yangilik yig'ish.
    Qaytaradi: (matn, yuklash muammosi bor-yo'qligi).
    """
    ut = user_text or ""
    if not regex_triggers_kun_ku_fetch(ut):
        return "", False
    seed = _news_site_seed(ut)
    if seed is None:
        return "", True
    return await _digest_from_seed(seed, ut, max_urls)


async def gather_url_context(user_text: str, max_urls: int = 3) -> str:
    """
    Universal http(s) havolalar + (ixtiyoriy) kun/ku yangilik digest.
    """
    ut = user_text or ""
    urls = extract_http_urls(ut, max_n=max_urls * 2)
    seed = _news_site_seed(ut)
    want_digest = bool(
        seed and (_wants_news_digest(ut) or regex_triggers_kun_ku_fetch(ut))
    )

    if want_digest and (not urls or not _urls_look_like_articles(urls)):
        if seed is None:
            return ""
        ctx, _ = await _digest_from_seed(seed, ut, max_urls)
        return ctx

    if urls:
        chunks: list[str] = []
        for u in urls[:max_urls]:
            body = await fetch_web_content(u)
            chunks.append(f"--- {u} ---\n{body}")
        return "\n\n".join(chunks)

    return ""


async def read_document_text(bot: Bot, document: Document) -> str:
    fname = (document.file_name or "").lower()
    mime = (document.mime_type or "").lower()
    is_pdf = mime == "application/pdf" or fname.endswith(".pdf")

    max_b = _MAX_PDF_BYTES if is_pdf else _MAX_PLAIN_BYTES
    if document.file_size and document.file_size > max_b:
        return f"[Fayl juda katta ({max_b // (1024 * 1024)}MB cheklovi)]"

    buf = BytesIO()
    try:
        await bot.download(document, destination=buf)
    except Exception as e:
        return f"[Fayl yuklab bo'lmadi: {e!s}]"

    raw = buf.getvalue()
    if is_pdf:
        try:
            return await asyncio.to_thread(_extract_pdf_text_sync, raw)
        except Exception as e:
            log.warning("PDF o'qilmadi: %s", e)
            return f"[PDF matni chiqarilmadi: {e!s}]"

    if len(raw) > _MAX_TEXT_FILE:
        raw = raw[:_MAX_TEXT_FILE]
    try:
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return "[Matn sifatida o'qib bo'lmagan fayl]"


async def build_extra_context(bot: Bot, message: Message) -> tuple[str, bool]:
    """
    Qaytaradi: (LLM uchun qo'shimcha matn, manba xatosi bo'lganmi).
    Xato bo'lsa LLM tushunishi uchun qisqa izoh qoldiriladi.
    """
    parts: list[str] = []
    had_error = False
    ut = message.text or message.caption or ""
    ctx = await gather_url_context(ut)
    if ctx:
        if any(_is_error_snippet(line) for line in ctx.splitlines()):
            had_error = True
        parts.append(ctx)
    if message.document:
        doc_text = await read_document_text(bot, message.document)
        if doc_text:
            if _is_error_snippet(doc_text):
                had_error = True
            parts.append("FAYL DAN:\n" + doc_text[:8000])

    extra = "\n\n".join(parts).strip()
    if had_error and extra:
        extra = extra + CONTEXT_SOFT_FAILURE_FOR_MODEL
    return extra, had_error
