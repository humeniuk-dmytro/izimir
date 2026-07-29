from __future__ import annotations

from telethon import TelegramClient

from izimir.config import Settings


def make_user_client(settings: Settings) -> TelegramClient:
    return TelegramClient(
        settings.user_session,
        settings.api_id,
        settings.api_hash,
    )


def make_bot_client(settings: Settings) -> TelegramClient:
    return TelegramClient(
        settings.bot_session,
        settings.api_id,
        settings.api_hash,
    )


async def user_authorized(user_client: TelegramClient) -> bool:
    """Is the userbot session usable? Never raises.

    Everything that needs the user account gates on this, so a connection
    hiccup must degrade to "not authorized" instead of taking the process down.
    Note telethon caches the answer until log_out, so a session revoked from
    Telegram → Devices still reads as authorized until a request actually fails.
    """
    try:
        return bool(await user_client.is_user_authorized())
    except Exception:
        return False
