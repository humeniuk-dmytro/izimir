"""Tests for t.me link normalization (shared by the bot and the Mini App)."""

from __future__ import annotations

import pytest

from izimir.links import invite_hash, normalize_group_link

INVITE = "AbCdEfGhIjKlMn"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://t.me/izmirmarket", "https://t.me/izmirmarket"),
        ("http://t.me/izmirmarket", "https://t.me/izmirmarket"),
        ("https://www.t.me/izmirmarket", "https://t.me/izmirmarket"),
        ("t.me/izmirmarket", "https://t.me/izmirmarket"),
        ("T.ME/izmirmarket", "https://t.me/izmirmarket"),
        ("@izmirmarket", "https://t.me/izmirmarket"),
        ("izmirmarket", "https://t.me/izmirmarket"),
        ("  https://t.me/izmirmarket/  ", "https://t.me/izmirmarket"),
        ("https://t.me/izmirmarket?start=1", "https://t.me/izmirmarket"),
        ("https://t.me/s/izmirmarket", "https://t.me/izmirmarket"),
        ("https://t.me/nashivizmire#top", "https://t.me/nashivizmire"),
        (f"https://t.me/+{INVITE}", f"https://t.me/+{INVITE}"),
        (f"https://t.me/joinchat/{INVITE}", f"https://t.me/+{INVITE}"),
        # official mirrors telethon resolves too — used to work via get_entity
        ("https://telegram.me/izmirmarket", "https://t.me/izmirmarket"),
        ("https://telegram.dog/izmirmarket", "https://t.me/izmirmarket"),
        (f"https://telegram.me/joinchat/{INVITE}", f"https://t.me/+{INVITE}"),
        # message link copied from mobile → keep the group
        ("https://t.me/izmirmarket/12345", "https://t.me/izmirmarket"),
    ],
)
def test_normalize_accepts(raw, expected):
    assert normalize_group_link(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "привет",
        "https://example.com/izmirmarket",
        "https://t.me/c/1234567890/42",  # private message link, not a group
        "https://t.me/ab",  # username too short
        "https://t.me/",
        "https://t.me/bad-name",  # '-' is not allowed in usernames
        "https://t.me/+905551234567",  # phone link, not an invite
    ],
)
def test_normalize_rejects(raw):
    assert normalize_group_link(raw) is None


def test_phone_link_is_not_treated_as_an_invite():
    assert invite_hash("https://t.me/+905551234567") is None


def test_invite_hash_only_for_private_links():
    assert invite_hash(f"https://t.me/+{INVITE}") == INVITE
    assert invite_hash(f"t.me/joinchat/{INVITE}") == INVITE
    assert invite_hash("https://t.me/izmirmarket") is None
    assert invite_hash("привет") is None
