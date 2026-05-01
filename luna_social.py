"""Guruh xabarlari: taqiqlangan / minnatdor / oddiy — Qwen bilan bir qadam JSON."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from openai import OpenAI

from luna_prompts import GROUP_SOCIAL_GATE_PROMPT

log = logging.getLogger(__name__)

_TONES = frozenset({"FORBIDDEN", "APPRECIATIVE", "NEUTRAL"})


def _extract_json(raw: str) -> dict[str, Any]:
    t = (raw or "").strip()
    if "```" in t:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", t, re.I)
        if m:
            t = m.group(1).strip()
    return json.loads(t)


def _fallback_appreciative() -> str:
    return "Sizga ham rahmat — iliq so'zlar uchun minnatdorman."


async def analyze_group_social(
    client: OpenAI,
    model: str,
    user_text: str,
) -> tuple[str, str | None]:
    """
    Qaytaradi: (tone, short_reply).
    short_reply faqat APPRECIATIVE uchun; xato yoki noaniqlikda NEUTRAL, javob yo'q.
    """
    text = (user_text or "").strip()
    if len(text) < 2:
        return "NEUTRAL", None

    mdl = os.environ.get("QWEN_SOCIAL_MODEL") or model
    loop = asyncio.get_running_loop()

    def _call() -> str:
        r = client.chat.completions.create(
            model=mdl,
            messages=[
                {"role": "system", "content": GROUP_SOCIAL_GATE_PROMPT},
                {"role": "user", "content": text[:4000]},
            ],
            max_tokens=350,
            temperature=0.2,
        )
        return (r.choices[0].message.content or "").strip()

    try:
        raw = await loop.run_in_executor(None, _call)
        data = _extract_json(raw)
        tone = str(data.get("tone", "NEUTRAL")).upper()
        if tone not in _TONES:
            tone = "NEUTRAL"
        sr = data.get("short_reply")
        reply: str | None = None
        if isinstance(sr, str) and sr.strip():
            reply = sr.strip()[:800]
        if tone == "APPRECIATIVE":
            if not reply:
                reply = _fallback_appreciative()
            return tone, reply
        if tone == "FORBIDDEN":
            return tone, None
        return "NEUTRAL", None
    except Exception as e:
        log.debug("Guruh ijtimoiy tahlil: %s", e)
        return "NEUTRAL", None
