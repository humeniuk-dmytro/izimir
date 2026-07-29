"""Tests for add/remove group.

The important cases are the ones that used to fail silently: a link that isn't
a group at all, a user profile stored as an active group, and re-adding a group
whose stored link or access_hash went stale.
"""

from __future__ import annotations

from telethon.tl.types import Channel, Chat, User

from izimir import texts
from izimir.groups import add_group_by_link, add_group_message, classify_entity

LINK = "https://t.me/izmirmarket"


def make_channel(*, megagroup=True, broadcast=False, id_=101, access_hash=555):
    return Channel(
        id=id_,
        title="Барахолка Измир",
        photo=None,
        date=None,
        megagroup=megagroup,
        broadcast=broadcast,
        access_hash=access_hash,
        username="izmirmarket",
    )


class FakeUserClient:
    """Minimal stand-in for TelegramClient: resolves to one entity, records joins."""

    def __init__(self, entity):
        self.entity = entity
        self.requests = []

    async def get_entity(self, link):
        return self.entity

    async def __call__(self, request):
        self.requests.append(request)
        return None


# --- classify_entity -----------------------------------------------------


def test_classify_entity():
    assert classify_entity(make_channel()) == "group"
    assert classify_entity(make_channel(megagroup=False, broadcast=True)) == "channel"
    assert (
        classify_entity(
            Chat(
                id=1,
                title="T",
                photo=None,
                participants_count=2,
                date=None,
                version=1,
            )
        )
        == "group"
    )
    assert classify_entity(User(id=1)) is None


# --- add_group_by_link ---------------------------------------------------


async def test_add_megagroup(db):
    client = FakeUserClient(make_channel())
    status, title = await add_group_by_link(client, db, "@izmirmarket")
    assert status == "added"
    assert title == "Барахолка Измир"
    groups = await db.list_groups()
    assert groups[0]["group_link"] == LINK  # stored normalized
    assert client.requests, "the user account must actually join the group"


async def test_add_broadcast_channel_is_labeled(db):
    client = FakeUserClient(make_channel(megagroup=False, broadcast=True))
    status, _ = await add_group_by_link(client, db, LINK)
    assert status == "added_channel"
    assert len(await db.list_groups()) == 1


async def test_user_profile_is_refused_and_not_stored(db):
    client = FakeUserClient(User(id=42, username="durov"))
    status, _ = await add_group_by_link(client, db, "https://t.me/durov")
    assert status == "not_a_group"
    assert await db.list_groups() == []
    assert not client.requests, "must not join anything it then refuses"


async def test_bad_link_never_touches_telegram(db):
    client = FakeUserClient(make_channel())
    status, detail = await add_group_by_link(client, db, "привет")
    assert status == "bad_link"
    assert detail == "привет"
    assert await db.list_groups() == []


async def test_resolve_failure_reports_the_error(db):
    class Failing(FakeUserClient):
        async def get_entity(self, link):
            raise RuntimeError('No user has "izmirmarket" as username')

    status, detail = await add_group_by_link(Failing(None), db, LINK)
    assert status == "error"
    assert "izmirmarket" in detail


async def test_readding_repairs_stale_link_and_revives_group(db):
    await db.add_group(101, "https://t.me/old_link", "Old title", None)
    await db.deactivate_group(101)

    client = FakeUserClient(make_channel())
    status, _ = await add_group_by_link(client, db, LINK)

    assert status == "exists"
    groups = await db.list_groups()
    assert len(groups) == 1
    assert groups[0]["group_link"] == LINK
    assert groups[0]["group_title"] == "Барахолка Измир"
    assert groups[0]["is_active"] == 1
    assert (await db.get_active_groups())[0]["access_hash"] == 555


async def test_readding_keeps_known_access_hash_when_new_one_is_missing(db):
    await db.add_group(101, LINK, "Барахолка Измир", 555)
    client = FakeUserClient(make_channel(access_hash=None))
    status, _ = await add_group_by_link(client, db, LINK)
    assert status == "exists"
    assert (await db.get_active_groups())[0]["access_hash"] == 555


# --- add_group_message ---------------------------------------------------


def test_add_group_message_covers_every_status():
    assert "Барахолка" in add_group_message("added", "Барахолка")
    assert add_group_message("added_channel", "К") == texts.GROUP_CHANNEL_ADDED.format(
        title="К"
    )
    assert add_group_message("bad_link", "привет") == texts.GROUP_BAD_LINK
    assert add_group_message("not_a_group", "durov") == texts.GROUP_NOT_A_GROUP.format(
        title="durov"
    )
    assert "30" in add_group_message("flood", "30")
    assert "boom" in add_group_message("error", "boom")
