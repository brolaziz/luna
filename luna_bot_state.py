"""bot_state kolleksiyasi — oxirgi buyruq metasi."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)


async def record_bot_state_intent(
    db: Any | None,
    intent: str,
    detail: str = "",
) -> None:
    if db is None:
        return
    coll_name = os.environ.get("MONGO_BOT_STATE_COLLECTION", "bot_state")
    try:
        await db[coll_name].update_one(
            {"_id": "singleton"},
            {
                "$set": {
                    "last_intent": intent,
                    "last_intent_detail": detail[:2000],
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
    except Exception as e:
        log.debug("bot_state yangilanmadi: %s", e)
