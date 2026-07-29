"""Group add/remove logic shared by bot commands and the Mini App queue.

Both /add_group and the Mini App "add group" action need the same
resolve→join→persist flow (it requires the user client), so it lives here.
"""

from __future__ import annotations

import logging

from telethon import TelegramClient
from telethon.errors import FloodWaitError, UserAlreadyParticipantError
from telethon.tl.functions.channels import JoinChannelRequest, LeaveChannelRequest
from telethon.tl.functions.messages import ImportChatInviteRequest
from telethon.tl.types import Channel, Chat

from izimir import texts
from izimir.db import Database
from izimir.links import invite_hash, normalize_group_link

log = logging.getLogger(__name__)


def classify_entity(entity) -> str | None:
    """``"group"`` for (mega)groups and basic chats, ``"channel"`` for broadcast
    channels, ``None`` for anything we must not monitor (users, bots, forbidden).
    """
    if isinstance(entity, Channel):
        return "channel" if entity.broadcast and not entity.megagroup else "group"
    if isinstance(entity, Chat):
        return "group"
    return None


def add_group_message(status: str, detail: str) -> str:
    """Owner-facing text for an add_group outcome (same for bot and Mini App)."""
    if status == "added":
        return texts.GROUP_ADDED.format(title=detail)
    if status == "added_channel":
        return texts.GROUP_CHANNEL_ADDED.format(title=detail)
    if status == "exists":
        return texts.GROUP_EXISTS.format(title=detail)
    if status == "flood":
        return texts.GROUP_FLOOD.format(seconds=detail)
    if status == "bad_link":
        return texts.GROUP_BAD_LINK
    if status == "not_a_group":
        return texts.GROUP_NOT_A_GROUP.format(title=detail)
    return texts.GROUP_JOIN_FAILED.format(error=detail)


async def add_group_by_link(
    user_client: TelegramClient, db: Database, raw_link: str
) -> tuple[str, str]:
    """Resolve a link, join with the user account, persist with access_hash.

    Returns ``(status, detail)`` where status is one of ``added`` /
    ``added_channel`` / ``exists`` / ``flood`` / ``bad_link`` / ``not_a_group``
    / ``error`` and detail is the group title (or error text / flood seconds).
    """
    link = normalize_group_link(raw_link)
    if link is None:
        return "bad_link", raw_link

    hash_ = invite_hash(link)
    try:
        if hash_:
            try:
                updates = await user_client(ImportChatInviteRequest(hash_))
                chats = list(getattr(updates, "chats", None) or [])
                if not chats:
                    return "error", "invite accepted but returned no chat"
                entity = chats[0]
            except UserAlreadyParticipantError:
                entity = await user_client.get_entity(link)
        else:
            entity = await user_client.get_entity(link)
    except FloodWaitError as e:
        return "flood", str(e.seconds)
    except Exception as e:
        return "error", str(e)

    title = (
        getattr(entity, "title", "")
        or getattr(entity, "username", "")
        or str(getattr(entity, "id", raw_link))
    )
    # Classify *before* joining: a user/bot link used to resolve fine, skip the
    # join, and still land in the DB as an active group that silently failed
    # every scan afterwards.
    kind = classify_entity(entity)
    if kind is None:
        return "not_a_group", title

    if not hash_ and isinstance(entity, Channel):
        try:
            await user_client(JoinChannelRequest(entity))
        except UserAlreadyParticipantError:
            pass
        except FloodWaitError as e:
            return "flood", str(e.seconds)
        except Exception as e:
            return "error", str(e)

    group_id = entity.id
    access_hash = getattr(entity, "access_hash", None)
    if await db.add_group(group_id, link, title, access_hash):
        return ("added" if kind == "group" else "added_channel"), title
    # Already known: repair a stale link/access_hash and reactivate it, so
    # re-adding a group is a working way to fix one that went ❌.
    await db.update_group(group_id, link, title, access_hash)
    return "exists", title


async def remove_group_by_link(
    user_client: TelegramClient, db: Database, raw_link: str
) -> bool:
    """Remove a group from the DB and leave it with the user account."""
    link = normalize_group_link(raw_link) or raw_link
    try:
        entity = await user_client.get_entity(link)
        removed = await db.remove_group(entity.id)
        if removed and isinstance(entity, Channel):
            try:
                await user_client(LeaveChannelRequest(entity))
            except Exception as e:
                log.warning("Failed to leave group %s: %s", link, e)
    except Exception:
        # Fall back to an exact link match — try both the normalized form and
        # what the caller passed, since older rows store the raw link.
        removed = await db.remove_group_by_link(link)
        if not removed and raw_link != link:
            removed = await db.remove_group_by_link(raw_link)
    return removed
