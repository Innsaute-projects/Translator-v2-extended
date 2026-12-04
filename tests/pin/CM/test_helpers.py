"""Characterization (pin) tests for translatebot/commands/helpers.py: permission guards, channel lookup, link fetch.

They describe what the code does now, odd results included. Odd results carry a `# pinned as-is:` comment.
"""
import discord
import pytest

from fakes.discord_fakes import forbidden
from translatebot.commands.helpers import (
    _NO_ACCESS, _can_read, _fetch_linked_message, _guild_id, _on_demand_note, _readable_channel, _require_activated,
    _require_admin, _require_ask_access, _require_guild, _require_owner, is_admin, is_owner,
)
from translatebot.config import cfg

NO_ACCESS = "❌ Couldn't find that message, or you don't have access to it."
NOT_ACTIVATED = "This server must be activated with `/password` first."
SERVER_ONLY = "This command can only be used in a server."
ADMIN_DENIED = "Only the server owner or an administrator can do this."
OWNER_DENIED = "Only the bot owner can do this."
ASK_DENIED = "You're not allowed to use this command. Ask the bot owner to add you with `/askallow`."


def test_no_access_text_is_pinned():
    assert _NO_ACCESS == NO_ACCESS


def _sent(interaction):
    """(kind, content, ephemeral) for everything the bot sent to this interaction."""
    return [(s.kind, s.content, s.ephemeral) for s in interaction.sent]


async def _deferred(interaction):
    await interaction.response.defer(ephemeral=True)
    return interaction


# --- who may do what ---------------------------------------------------------------------------------------------

def test_is_owner_is_true_only_for_the_bot_owner(fake_discord):
    assert is_owner(fake_discord.interaction(fake_discord.users[100], None)) is True
    assert is_owner(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])) is False


def test_is_admin_is_false_in_a_dm_even_for_the_bot_owner(fake_discord):
    # pinned as-is: outside a server nobody is an admin, not even the bot owner
    assert is_admin(fake_discord.interaction(fake_discord.users[100], None)) is False


def test_is_admin_is_true_for_the_guild_owner_and_administrator(fake_discord):
    assert is_admin(fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])) is True


def test_is_admin_is_false_for_a_plain_member(fake_discord):
    assert is_admin(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])) is False


def test_is_admin_is_true_for_a_member_with_the_administrator_permission(fake_discord):
    guild = fake_discord.guilds[111]
    gus = fake_discord.member(guild, 207, "Gus", permissions=discord.Permissions(administrator=True))
    assert is_admin(fake_discord.interaction(gus, fake_discord.channels[3000])) is True


async def test_require_guild_allows_silently_in_a_server(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_guild(interaction) is True
    assert interaction.sent == []


async def test_require_guild_refuses_a_dm_with_an_ephemeral_reply(fake_discord):
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _require_guild(interaction) is False
    assert _sent(interaction) == [("response", SERVER_ONLY, True)]


async def test_require_activated_allows_an_activated_guild_silently(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_activated(interaction, flow_bot) is True
    assert interaction.sent == []


async def test_require_activated_refuses_an_unactivated_guild(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(333, 206), fake_discord.channels[5000])
    assert await _require_activated(interaction, flow_bot) is False
    assert _sent(interaction) == [("response", NOT_ACTIVATED, True)]


async def test_require_activated_in_a_dm_sends_only_the_guild_denial(flow_bot, fake_discord):
    # pinned as-is: the guild check short-circuits, so a DM never also gets the activation message
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _require_activated(interaction, flow_bot) is False
    assert _sent(interaction) == [("response", SERVER_ONLY, True)]


async def test_require_admin_allows_the_guild_owner_silently(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    assert await _require_admin(interaction) is True
    assert interaction.sent == []


async def test_require_admin_refuses_with_the_default_action(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_admin(interaction) is False
    assert _sent(interaction) == [("response", ADMIN_DENIED, True)]


async def test_require_admin_refuses_with_a_custom_action(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_admin(interaction, "manage the glossary") is False
    assert _sent(interaction) == [("response", "Only the server owner or an administrator can manage the glossary.", True)]


async def test_require_admin_in_a_dm_gives_the_admin_denial_not_the_server_one(fake_discord):
    # pinned as-is: _require_admin does not check for a guild first, so a DM gets the admin text
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _require_admin(interaction) is False
    assert _sent(interaction) == [("response", ADMIN_DENIED, True)]


async def test_require_owner_allows_the_bot_owner_silently_even_in_a_dm(fake_discord):
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _require_owner(interaction) is True
    assert interaction.sent == []


async def test_require_owner_refuses_with_the_default_action(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_owner(interaction) is False
    assert _sent(interaction) == [("response", OWNER_DENIED, True)]


async def test_require_owner_refuses_with_a_custom_action(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_owner(interaction, "restart the bot") is False
    assert _sent(interaction) == [("response", "Only the bot owner can restart the bot.", True)]


async def test_require_owner_refuses_the_guild_owner_who_is_not_the_bot_owner(fake_discord):
    # pinned as-is: owning the server does not count as bot owner
    interaction = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    assert await _require_owner(interaction) is False
    assert _sent(interaction) == [("response", OWNER_DENIED, True)]


async def test_require_ask_access_allows_a_user_on_the_list_silently(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), fake_discord.channels[3000])
    assert await _require_ask_access(interaction, flow_bot) is True
    assert interaction.sent == []


async def test_require_ask_access_allows_the_bot_owner_who_is_not_on_the_list(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _require_ask_access(interaction, flow_bot) is True
    assert interaction.sent == []


async def test_require_ask_access_refuses_a_user_not_allowed(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _require_ask_access(interaction, flow_bot) is False
    assert _sent(interaction) == [("response", ASK_DENIED, True)]


# --- small helpers -----------------------------------------------------------------------------------------------

def test_guild_id_returns_the_server_id(fake_discord):
    assert _guild_id(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])) == 111


def test_guild_id_raises_in_a_dm(fake_discord):
    with pytest.raises(RuntimeError) as raised:
        _guild_id(fake_discord.interaction(fake_discord.users[100], None))
    assert str(raised.value) == "Guild ID required for a server-only command"


def test_on_demand_note_names_the_force_translate_emoji():
    cfg.FORCE_TRANSLATE_EMOJI = "🌐"
    assert _on_demand_note() == (
        "-# This only affects auto-translation. Anyone can still translate these messages on demand, "
        "including the 🌐 reaction (which posts publicly)."
    )


def test_on_demand_note_without_an_emoji_has_no_reaction_clause():
    cfg.FORCE_TRANSLATE_EMOJI = ""
    assert _on_demand_note() == (
        "-# This only affects auto-translation. Anyone can still translate these messages on demand."
    )


@pytest.mark.parametrize(("view", "history", "expected"), [
    (True, True, True),
    (True, False, False),
    (False, True, False),
    (False, False, False),
])
def test_can_read_needs_both_view_channel_and_read_message_history(view, history, expected):
    permissions = discord.Permissions(view_channel=view, read_message_history=history)
    assert _can_read(permissions) is expected


# --- readable channels -------------------------------------------------------------------------------------------

async def test_readable_channel_none_gives_the_current_channel(fake_discord):
    channel = fake_discord.channels[3000]
    assert await _readable_channel(fake_discord.interaction(fake_discord.member_of(111, 206), channel), None) is channel


async def test_readable_channel_with_the_current_channel_id_gives_it_too(fake_discord):
    channel = fake_discord.channels[3000]
    assert await _readable_channel(fake_discord.interaction(fake_discord.member_of(111, 206), channel), 3000) is channel


async def test_readable_channel_zero_counts_as_no_channel(fake_discord):
    # pinned as-is: `not channel_id` treats 0 like None, so it falls back to the current channel
    channel = fake_discord.channels[3000]
    assert await _readable_channel(fake_discord.interaction(fake_discord.member_of(111, 206), channel), 0) is channel


async def test_readable_channel_current_channel_unreadable_gives_none(fake_discord):
    channel = fake_discord.channels[3000]
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), channel,
                                           permissions=discord.Permissions.none())
    assert await _readable_channel(interaction, None) is None


async def test_readable_channel_another_channel_in_the_server_is_readable(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _readable_channel(interaction, 3001) is fake_discord.channels[3001]


async def test_readable_channel_with_an_override_to_no_permissions_gives_none(fake_discord):
    channel = fake_discord.channels[3001]
    channel.overrides[206] = discord.Permissions.none()
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _readable_channel(interaction, 3001) is None


async def test_readable_channel_unknown_id_gives_none(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _readable_channel(interaction, 999999) is None


async def test_readable_channel_from_another_server_gives_none(fake_discord):
    # pinned as-is: channel 4000 belongs to guild 222; the lookup only searches the invoking guild
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    assert await _readable_channel(interaction, 4000) is None


async def test_readable_channel_in_a_dm_gives_none_for_any_channel_id(fake_discord):
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    assert await _readable_channel(interaction, 3000) is None


# pinned as-is: discord.Thread (discord.py 2.7.1) has no get_member(), so for every plain user in a private thread
# the `channel.get_member(...)` call raises AttributeError before the fetch_member() fallback can run; the
# membership branch below is therefore unreachable in practice and the AttributeError escapes the handler.
async def test_readable_channel_private_thread_fails_for_a_non_member_with_attribute_error(fake_discord):
    parent = fake_discord.channels[3000]
    fake_discord.thread(parent, 3101, "secret", private=True, members=[201])
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), parent)
    with pytest.raises(AttributeError, match="'FakeThread' object has no attribute 'get_member'"):
        await _readable_channel(interaction, 3101)


async def test_readable_channel_private_thread_fails_for_a_member_with_attribute_error(fake_discord):
    parent = fake_discord.channels[3000]
    fake_discord.thread(parent, 3101, "secret", private=True, members=[201])
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), parent)
    with pytest.raises(AttributeError, match="'FakeThread' object has no attribute 'get_member'"):
        await _readable_channel(interaction, 3101)


async def test_readable_channel_private_thread_gives_the_administrator_the_thread_without_membership(fake_discord):
    # pinned as-is: manage_threads (admins hold it) skips the membership check, so 205 is not in the thread
    parent = fake_discord.channels[3000]
    thread = fake_discord.thread(parent, 3101, "secret", private=True, members=[201])
    interaction = fake_discord.interaction(fake_discord.member_of(111, 205), parent)
    assert await _readable_channel(interaction, 3101) is thread


async def test_readable_channel_fetches_an_archived_thread(fake_discord):
    parent = fake_discord.channels[3000]
    thread = fake_discord.thread(parent, 3102, "old-thread", archived=True)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), parent)
    assert await _readable_channel(interaction, 3102) is thread


# --- linked messages ---------------------------------------------------------------------------------------------

async def test_fetch_linked_message_rejects_text_without_an_id(fake_discord):
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    assert await _fetch_linked_message(interaction, "nonsense") is None
    assert _sent(interaction) == [
        ("defer", None, True),
        ("followup", "❌ Couldn't find a message ID in that link.", True),
    ]


async def test_fetch_linked_message_to_an_unreadable_channel_gives_no_access(fake_discord):
    channel = fake_discord.channels[3002]
    channel.overrides[206] = discord.Permissions.none()
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    link = f"https://discord.com/channels/111/{channel.id}/123456789012345678"
    assert await _fetch_linked_message(interaction, link) is None
    assert _sent(interaction)[-1] == ("followup", NO_ACCESS, True)


async def test_fetch_linked_message_with_an_unknown_message_gives_no_access(fake_discord):
    channel = fake_discord.channels[3001]
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    assert await _fetch_linked_message(interaction, f"https://discord.com/channels/111/{channel.id}/999999") is None
    assert _sent(interaction)[-1] == ("followup", NO_ACCESS, True)


async def test_fetch_linked_message_when_discord_refuses_the_fetch_gives_no_access(fake_discord):
    channel = fake_discord.channels[3001]
    msg = fake_discord.message(channel, fake_discord.member_of(111, 206), "Hallo")
    channel.raise_on["fetch_message"] = forbidden()
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    assert await _fetch_linked_message(interaction, f"https://discord.com/channels/111/{channel.id}/{msg.id}") is None
    assert _sent(interaction)[-1] == ("followup", NO_ACCESS, True)


async def test_fetch_linked_message_returns_the_message_for_a_full_link(fake_discord):
    channel = fake_discord.channels[3001]
    msg = fake_discord.message(channel, fake_discord.member_of(111, 206), "Hallo")
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    found = await _fetch_linked_message(interaction, f"https://discord.com/channels/111/{channel.id}/{msg.id}")
    assert found is msg
    assert _sent(interaction) == [("defer", None, True)]
    assert channel.sent == []


async def test_fetch_linked_message_returns_the_message_for_a_bare_id_in_the_current_channel(fake_discord):
    channel = fake_discord.channels[3001]
    msg = fake_discord.message(channel, fake_discord.member_of(111, 206), "Hallo")
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), channel))
    found = await _fetch_linked_message(interaction, str(msg.id))
    assert found is msg
    assert _sent(interaction) == [("defer", None, True)]


async def test_fetch_linked_message_bare_id_only_looks_in_the_current_channel(fake_discord):
    # pinned as-is: a bare id has no channel part, so it is searched for in the channel the command ran in
    msg = fake_discord.message(fake_discord.channels[3001], fake_discord.member_of(111, 206), "Hallo")
    interaction = await _deferred(fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]))
    assert await _fetch_linked_message(interaction, str(msg.id)) is None
    assert _sent(interaction)[-1] == ("followup", NO_ACCESS, True)
