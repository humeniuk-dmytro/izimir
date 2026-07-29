"""Telegram group link parsing, shared by the bot and the Mini App.

Deliberately telethon-free: the web process must be able to reject a bad link
with a 400 before it queues anything, and it has no user client to resolve with.
"""

from __future__ import annotations

import re

# Public usernames are 5-32 chars, but stay permissive: wrongly rejecting a
# link the old code accepted is the worse failure here.
_PUBLIC_RE = re.compile(r"^([a-zA-Z0-9_]{3,32})$")
_INVITE_RE = re.compile(r"^(?:\+|joinchat/)([a-zA-Z0-9_-]{12,})$")
# telegram.me / telegram.dog are official mirrors telethon resolves too.
_HOST_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/", re.IGNORECASE
)


def _path(raw: str) -> str | None:
    """Reduce any accepted form to the path after t.me/, or None."""
    s = raw.strip().split("?", 1)[0].split("#", 1)[0].strip("/")
    if not s:
        return None
    if _HOST_RE.match(s + "/"):
        s = _HOST_RE.sub("", s + "/", count=1).rstrip("/")
    elif "/" in s or "." in s:
        return None  # some other URL/host — not a Telegram link
    else:
        return s.lstrip("@")
    if not s:
        return None
    # /s/name is the web-preview form of a public channel.
    if s.lower().startswith("s/"):
        s = s[2:]
    # A message link inside a public group (t.me/name/12345) is what people
    # copy from mobile most often — keep the group and drop the message id.
    # t.me/c/<internal id>/<msg> stays unsupported: 'c' is not a username.
    head, _, tail = s.partition("/")
    if tail.isdigit() and head.lower() != "c":
        s = head
    return s or None


def _invite_from_path(path: str) -> str | None:
    invite = _INVITE_RE.match(path)
    if not invite:
        return None
    # https://t.me/+905551234567 is a phone number, not an invite — feeding it
    # to ImportChatInviteRequest just yields a cryptic InviteHashInvalidError.
    return None if invite.group(1).isdigit() else invite.group(1)


def normalize_group_link(raw: str) -> str | None:
    """Canonicalize a group link to ``https://t.me/<name>`` / ``https://t.me/+<hash>``.

    Accepts ``@name``, ``name``, ``t.me/name``, ``https://t.me/s/name?x=1``,
    ``t.me/name/12345``, the telegram.me/telegram.dog mirrors, invite links, and
    trailing slashes. Returns None when the input is not a Telegram group link
    at all (empty, another host, a message link such as ``t.me/c/1/2``, a phone
    link, or too short a username).
    """
    path = _path(raw)
    if path is None:
        return None
    hash_ = _invite_from_path(path)
    if hash_:
        return f"https://t.me/+{hash_}"
    public = _PUBLIC_RE.match(path)
    return f"https://t.me/{public.group(1)}" if public else None


def invite_hash(link: str) -> str | None:
    """Invite hash of a private-group link, or None for a public link."""
    path = _path(link)
    return _invite_from_path(path) if path is not None else None
