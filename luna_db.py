"""MongoDB ulanishi (Motor). Xato bo'lsa None — bot xotirasiz ishlaydi."""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

log = logging.getLogger(__name__)


async def init_mongodb() -> tuple["AsyncIOMotorClient | None", "AsyncIOMotorDatabase | None"]:
    """
    MONGO_URL bo'lmasa yoki ulanish muvaffaqiyatsiz bo'lsa (None, None) qaytaradi.
    """
    url = os.environ.get("MONGO_URL", "").strip()
    if not url:
        log.warning(
            "MONGO_URL o'rnatilmagan — holat va suhbat xotirasi faqat xotirada (sessiya)."
        )
        return None, None

    db_name = os.environ.get("MONGO_DB_NAME", "luna").strip() or "luna"

    client: AsyncIOMotorClient | None = None
    try:
        from motor.motor_asyncio import AsyncIOMotorClient

        client = AsyncIOMotorClient(
            url,
            serverSelectionTimeoutMS=10_000,
            connectTimeoutMS=10_000,
        )
        await client.admin.command("ping")
        db = client[db_name]
        log.debug("MongoDB ulanishi muvaffaq: db=%s", db_name)
        return client, db
    except Exception as e:
        log.error(
            "MongoDB'ga ulanib bo'lmadi, xotirasiz rejim: %s",
            e,
            exc_info=True,
        )
        if client is not None:
            client.close()
        return None, None


def close_mongo_client(client: "AsyncIOMotorClient | None") -> None:
    """Motor client.close() sinxron."""
    if client is not None:
        client.close()
