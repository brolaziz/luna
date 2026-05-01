"""Admin matn buyruqlarini Qwen orqali JSON intent sifatida aniqlash."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from openai import OpenAI

from luna_prompts import INTENT_DETECTION_PROMPT

log = logging.getLogger(__name__)

_VALID = frozenset(
    {
        "NONE",
        "ALLOW_GROUP",
        "RESET_HISTORY",
        "SET_SCHEDULE",
        "DEACTIVATE",
        "ACTIVATE_OPEN",
        "SHOW_COMMANDS",
    }
)


@dataclass
class IntentResult:
    intent: str
    schedule_hhmm: str | None
    confidence: float


def _extract_json(raw: str) -> dict[str, Any]:
    t = (raw or "").strip()
    if "```" in t:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", t, re.I)
        if m:
            t = m.group(1).strip()
    return json.loads(t)


async def classify_admin_intent(
    client: OpenAI,
    model: str,
    user_text: str,
) -> IntentResult:
    text = (user_text or "").strip()
    if len(text) < 2:
        return IntentResult("NONE", None, 0.0)

    loop = asyncio.get_running_loop()

    def _call() -> str:
        r = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": INTENT_DETECTION_PROMPT},
                {"role": "user", "content": text[:4000]},
            ],
            max_tokens=220,
            temperature=0.1,
        )
        return (r.choices[0].message.content or "").strip()

    try:
        raw = await loop.run_in_executor(None, _call)
        data = _extract_json(raw)
        intent = str(data.get("intent", "NONE")).upper()
        if intent not in _VALID:
            intent = "NONE"
        conf = float(data.get("confidence", 0))
        if conf < 0:
            conf = 0.0
        if conf > 1:
            conf = 1.0
        hhmm = data.get("schedule_hhmm")
        if hhmm is not None:
            hhmm = str(hhmm).strip() or None
        return IntentResult(intent, hhmm, conf)
    except Exception as e:
        log.debug("Intent JSON parse: %s", e)
        return IntentResult("NONE", None, 0.0)
