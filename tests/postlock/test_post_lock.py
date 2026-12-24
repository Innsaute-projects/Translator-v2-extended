"""/postlock: locked forum posts (task 48; decisions.md 2026-12-24 W5 lines).

The forum 6000 of guild 111 holds the post 6001, made by Frieda (206). Mod (205) owns the server.
"""
import json

import discord
import pytest

from fakes.discord_fakes import forbidden, http_error, not_found
from translatebot.bot import forget, post_lock
from translatebot.bot.post_lock import SHOW_BUTTON_ID
from translatebot.config import HELD_MESSAGE_SECONDS, HELD_MESSAGES_PER_USER, POST_LOCK_PICKS
from translatebot.stores.guild import PostLockStore

FORUM, OTHER_FORUM, POST = 6000, 6010, 6001
GERMAN = "Guten Morgen, wie geht es euch allen heute?"


@pytest.fixture
def world(fake_discord):
    alpha = fake_discord.guilds[111]
    fake_discord.forum(alpha, FORUM, "extensions-sharing")
    fake_discord.forum(alpha, OTHER_FORUM, "other-forum")
    fake_discord.thread(fake_discord.channels[FORUM], POST, "Radiance", owner_id=206)
    # the bot may do what it needs in the forum
    fake_discord.channels[FORUM].overrides[900] = discord.Permissions(
        view_channel=True, send_messages_in_threads=True, manage_messages=True, read_message_history=True)
    return fake_discord


@pytest.fixture
def bot(flow_bot, world):
    flow_bot.post_locks.store.set_forums(111, [FORUM])
    return flow_bot


def person(world, user_id):
    return world.member_of(111, user_id)


async def open_panel(world, user_id, channel_id=POST):
    interaction = await world.command("postlock", world.interaction(person(world, user_id), world.channels[channel_id]))
    return interaction, interaction.last.extra.get("view")


def item(view, kind):
    return next((child for child in view.children if isinstance(child, kind)), None)


async def press(world, user_id, control, values=None, channel_id=POST, permissions=None):
    """Press a button or choose `values` in a menu, as `user_id` in that channel."""
    interaction = world.interaction(person(world, user_id), world.channels[channel_id])
    if permissions is not None:
        interaction.app_permissions = permissions
    if values is not None:
        control._values = list(values)
    await control.callback(interaction)
    return interaction


async def lock(world, user_id=206):
    _, view = await open_panel(world, user_id)
    return await press(world, user_id, item(view, discord.ui.Button))


def notices(world, post_id=POST):
    """The notices now in the post."""
    return [s.message for s in world.channels[post_id].sent
            if s.message in world.channels[post_id].messages and "This post is locked" in s.text]


def notice_button(world, post_id=POST):
    return next(s for s in reversed(world.channels[post_id].sent) if "This post is locked" in s.text).extra["view"].children[0]


async def say(world, user_id, text, post_id=POST):
    return await world.say(world.channels[post_id], person(world, user_id), text)


# --- who may open the panel ---

async def test_only_the_creator_and_admins_can_lock(bot, world):
    refused, view = await open_panel(world, 201)
    assert view is None and refused.last.ephemeral
    assert refused.last.content == "❌ Only the person who made this post, the server owner or an administrator can lock it."
    for user_id in (206, 205):
        opened, view = await open_panel(world, user_id)
        assert opened.last.ephemeral and item(view, discord.ui.Button).label == "Lock this post"


async def test_members_see_no_forum_menu_and_admins_do(bot, world):
    _, member_view = await open_panel(world, 206)
    _, admin_view = await open_panel(world, 205)
    assert item(member_view, discord.ui.ChannelSelect) is None
    menu = item(admin_view, discord.ui.ChannelSelect)
    assert [value.id for value in menu.default_values] == [FORUM]


async def test_refused_outside_a_post_and_in_a_forum_that_is_not_allowed(bot, world):
    outside, view = await open_panel(world, 206, channel_id=3000)
    assert view is None and outside.last.content == "❌ Use this inside a forum post."
    thread, view = await open_panel(world, 206, channel_id=3100)  # a thread of a text channel
    assert view is None and thread.last.content == "❌ Use this inside a forum post."
    world.thread(world.channels[OTHER_FORUM], 6011, owner_id=206)
    other, view = await open_panel(world, 206, channel_id=6011)
    assert view is None and "can't be locked" in other.last.content


async def test_needs_an_activated_server(bot, world):
    interaction = await world.command("postlock", world.interaction(world.member_of(333, 206), world.channels[5000]))
    assert interaction.last.content == "This server must be activated with `/password` first."


async def test_nothing_is_lockable_until_an_admin_picks_a_forum(flow_bot, world):
    assert flow_bot.post_locks.store.forums(111) == [3900]  # fixtures/data only
    _, view = await open_panel(world, 205, channel_id=3000)
    assert item(view, discord.ui.Button) is None
    shown = await press(world, 205, item(view, discord.ui.ChannelSelect), [world.channels[FORUM]], channel_id=3000)
    assert flow_bot.post_locks.store.forums(111) == [FORUM] and f"<#{FORUM}>" in shown.last.content
    _, view = await open_panel(world, 206)
    assert item(view, discord.ui.Button) is not None


async def test_the_panel_is_what_discord_accepts(bot, world):
    bot.post_locks.store.pick(111, FORUM, POST, [201, 202], [])
    _, view = await open_panel(world, 205)
    rows = view.to_components()
    assert [row["components"][0]["type"] for row in rows] == [2, 7, 8]  # button, people and roles, channels
    people, forums = rows[1]["components"][0], rows[2]["components"][0]
    assert (people["min_values"], people["max_values"]) == (0, POST_LOCK_PICKS) and POST_LOCK_PICKS <= 25
    assert people["default_values"] == [{"id": 201, "type": "user"}, {"id": 202, "type": "user"}]
    assert forums["channel_types"] == [15, 16]
    assert view.timeout and view.timeout < 15 * 60


# --- a locked post ---

async def test_locking_posts_one_notice_with_the_button(bot, world):
    pressed = await lock(world)
    assert pressed.last.content.startswith("🔒 **This post is locked.**")
    [notice] = notices(world)
    assert "<@206>" in notice.content
    sent = world.channels[POST].sent[-1]
    assert sent.extra["allowed_mentions"].to_dict() == {"parse": []}
    assert notice_button(world).custom_id == SHOW_BUTTON_ID
    assert bot.post_locks.store.lock_of(111, POST).notice == notice.id


async def test_others_are_deleted_and_the_creator_mods_and_bots_are_not(bot, world):
    await lock(world)
    manager = person(world, 202)
    manager.base_permissions = discord.Permissions(manager.base_permissions.value | discord.Permissions(manage_threads=True).value)
    world.member(world.guilds[111], 950, "OtherBot", bot=True)
    kept = [await say(world, user_id, "hello there") for user_id in (206, 202, 205, 950)]
    gone = [await say(world, user_id, "bro it doesn't work") for user_id in (201, 203)]
    assert [m.deleted for m in kept] == [False] * 4 and [m.deleted for m in gone] == [True, True]


async def test_picked_people_and_roles_can_talk(bot, world):
    role = world.role(world.guilds[111], 7000, "testers", members=[203])
    await lock(world)
    _, view = await open_panel(world, 206)
    await press(world, 206, item(view, discord.ui.MentionableSelect), [person(world, 201), role])
    state = bot.post_locks.store.lock_of(111, POST)
    assert (state.users, state.roles) == ({201}, {7000})
    assert not (await say(world, 201, "picked")).deleted
    assert not (await say(world, 203, "has the role")).deleted
    assert (await say(world, 204, "neither")).deleted


async def test_an_open_post_and_other_channels_are_left_alone(bot, world):
    before = await say(world, 201, "hello there")
    await lock(world)
    general = await say(world, 201, "hello there", post_id=3000)
    assert not before.deleted and not general.deleted


async def test_system_and_webhook_messages_stay(bot, world):
    await lock(world)
    post = world.channels[POST]
    pinned = world.message(post, person(world, 201), "")
    pinned.type = discord.MessageType.pins_add
    hook = world.message(post, person(world, 201), "from a webhook")
    hook.webhook_id = 42
    for message in (pinned, hook):
        await bot.on_message(message)
        assert not message.deleted


async def test_a_deleted_message_is_not_translated(bot, world, fake_model):
    await lock(world)
    assert (await say(world, 201, GERMAN)).deleted
    await world.settle()
    assert fake_model.requests == []
    fake_model.translations("Good morning, how are you all today?", source="de")
    await say(world, 206, GERMAN)
    await world.settle()
    assert len(fake_model.requests) == 1


async def test_unlocking_removes_the_notice_and_keeps_the_picks(bot, world):
    bot.post_locks.store.pick(111, FORUM, POST, [201], [])
    await lock(world)
    _, view = await open_panel(world, 206)
    button = item(view, discord.ui.Button)
    assert button.label == "Unlock this post"
    await press(world, 206, button)
    assert notices(world) == [] and not (await say(world, 203, "hi")).deleted
    state = bot.post_locks.store.post(111, POST)
    assert not state.locked and state.users == {201} and state.notice is None


async def test_the_button_does_what_it_said(bot, world):
    """Two panels open: the second "Lock" press leaves the post locked with one notice."""
    _, first = await open_panel(world, 206)
    _, second = await open_panel(world, 205)
    await press(world, 206, item(first, discord.ui.Button))
    await press(world, 205, item(second, discord.ui.Button))
    assert bot.post_locks.store.lock_of(111, POST) and len(notices(world)) == 1


async def test_rights_are_checked_again_on_every_press(bot, world):
    _, view = await open_panel(world, 206)
    bot.post_locks.store.set_forums(111, [])
    pressed = await press(world, 206, item(view, discord.ui.Button))
    assert "can't be locked" in pressed.last.content and pressed.last.extra["view"] is None
    assert bot.post_locks.store.lock_of(111, POST) is None
    _, view = await open_panel(world, 205)
    menu = item(view, discord.ui.ChannelSelect)
    mod = person(world, 205)
    world.guilds[111].owner_id, mod.base_permissions = 100, discord.Permissions.none()
    await press(world, 205, menu, [world.channels[FORUM]])
    assert bot.post_locks.store.forums(111) == []


async def test_locking_without_the_permissions_is_refused(bot, world):
    _, view = await open_panel(world, 206)
    pressed = await press(world, 206, item(view, discord.ui.Button), permissions=discord.Permissions(send_messages_in_threads=True))
    assert "I need **Manage Messages** here" in pressed.last.content
    assert bot.post_locks.store.lock_of(111, POST) is None


async def test_a_failed_notice_is_reported_and_tried_again(bot, world):
    world.channels[POST].raise_on["send"] = http_error(500)
    pressed = await lock(world)
    assert pressed.last.content == "⚠️ The post is locked, but I couldn't post the notice in it."
    del world.channels[POST].raise_on["send"]
    await say(world, 201, "hello?")
    assert len(notices(world)) == 1


# --- getting the text back ---

async def test_the_button_gives_the_text_back_as_typed(bot, world):
    await lock(world)
    text = "**bold** `code` <@206> https://example.com"
    await say(world, 201, text)
    pressed = await press(world, 201, notice_button(world))
    assert all(sent.ephemeral for sent in pressed.replies)
    assert "please don't write here" in pressed.replies[0].content and pressed.replies[1].content == text
    assert pressed.replies[1].extra["allowed_mentions"].to_dict() == {"parse": []}


async def test_people_only_get_their_own_messages_of_that_post(bot, world):
    world.thread(world.channels[FORUM], 6002, "Another", owner_id=206)
    await lock(world)
    bot.post_locks.store.lock(111, FORUM, 6002)
    await say(world, 201, "mine, here")
    await say(world, 201, "mine, elsewhere", post_id=6002)
    await say(world, 203, "someone else's")
    pressed = await press(world, 201, notice_button(world))
    assert [s.content for s in pressed.replies[1:]] == ["mine, here"]
    nothing = await press(world, 204, notice_button(world))
    assert len(nothing.replies) == 1 and nothing.last.content.startswith("ℹ️ I have no message of yours")


async def test_messages_are_held_for_five_minutes(bot, world, monkeypatch):
    assert HELD_MESSAGE_SECONDS == 300
    now = [1000.0]
    monkeypatch.setattr(post_lock.time, "monotonic", lambda: now[0])
    held = post_lock.HeldMessages()
    held.add(POST, 201, "first", False)
    now[0] += 299
    held.add(POST, 201, "second", False)
    assert [m.text for m in held.get(POST, 201)] == ["first", "second"]
    now[0] += 2
    assert [m.text for m in held.get(POST, 201)] == ["second"]
    now[0] += 300
    held.add(POST, 203, "someone else", False)  # adding lets go of everyone's expired ones
    assert list(held._held) == [(POST, 203)]


async def test_only_the_newest_messages_are_held(bot, world):
    await lock(world)
    for number in range(HELD_MESSAGES_PER_USER + 3):
        await say(world, 201, f"message {number}")
    pressed = await press(world, 201, notice_button(world))
    assert [s.content for s in pressed.replies[1:]] == [f"message {n}" for n in range(3, HELD_MESSAGES_PER_USER + 3)]


async def test_a_long_message_comes_back_whole(bot, world):
    await lock(world)
    text = "".join(chr(97 + i % 26) for i in range(4000))
    await say(world, 201, text)
    pressed = await press(world, 201, notice_button(world))
    assert "".join(s.content for s in pressed.replies[1:]) == text


async def test_a_message_with_only_a_file(bot, world):
    await lock(world)
    message = world.message(world.channels[POST], person(world, 201), "")
    message.attachments = [object()]
    await bot.on_message(message)
    pressed = await press(world, 201, notice_button(world))
    assert message.deleted and len(pressed.replies) == 1
    assert pressed.last.content.endswith("-# Files and stickers can't be brought back.")


# --- the notice stays findable ---

async def test_the_notice_moves_down_only_when_it_is_buried(bot, world):
    await lock(world)
    [first] = notices(world)
    await say(world, 201, "one")
    await say(world, 201, "two")
    assert notices(world) == [first]  # nothing below it: it stays
    await say(world, 206, "update: fixed the button")
    await say(world, 206, "and the other button")
    assert notices(world) == [first]  # talking alone never moves it
    await say(world, 201, "three")
    [second] = notices(world)
    assert second.id > first.id and world.channels[POST].messages[-1] is second
    await say(world, 203, "four")
    assert notices(world) == [second]


async def test_the_bots_own_notice_event_does_not_bury_it(bot, world):
    """Discord sends the bot its own message back, with the button on it."""
    await lock(world)
    [notice] = notices(world)
    button = discord.components.Button._raw_construct(type=discord.ComponentType.button, custom_id=SHOW_BUTTON_ID)
    row = discord.ActionRow.__new__(discord.ActionRow)
    row.children = [button]
    notice.components = [row]
    await bot.on_message(notice)
    await say(world, 201, "hello")
    assert notices(world) == [notice]
    own_post = await world.channels[POST].send("a translation")
    await bot.on_message(own_post)
    await say(world, 201, "hello")
    assert notices(world) != [notice]


async def test_a_deleted_notice_comes_back(bot, world):
    await lock(world)
    [notice] = notices(world)
    await world.delete(notice)
    assert bot.post_locks.store.lock_of(111, POST).notice is None
    await say(world, 201, "hello")
    assert len(notices(world)) == 1


async def test_after_a_restart_the_lock_and_the_button_still_work(bot, world, make_bot):
    await lock(world)
    [old] = notices(world)
    again = make_bot()
    world.attach(again)
    assert again.post_locks.store.lock_of(111, POST).notice == old.id
    message = world.message(world.channels[POST], person(world, 201), "hello")
    assert await again.post_locks.enforce(message)
    [new] = notices(world)
    assert new is not old
    view = again.post_locks.notice_view()
    assert view.is_persistent()
    pressed = await press(world, 201, view.children[0])
    assert pressed.last.content == "hello"


async def test_startup_registers_the_notice_button(flow_bot):
    assert any(child.custom_id == SHOW_BUTTON_ID for view in flow_bot.persistent_views for child in view.children)


# --- failures ---

async def test_a_message_discord_wont_delete_stays_and_the_mods_hear_once(bot, world, monkeypatch):
    alerts = []

    async def notify(text, guild_id=None):
        alerts.append((text, guild_id))
        return True
    monkeypatch.setattr(bot, "notify_log_channel", notify)
    await lock(world)
    for _ in range(2):
        message = world.message(world.channels[POST], person(world, 201), "hello")
        message.raise_on["delete"] = forbidden()
        await bot.on_message(message)
        assert not message.deleted
    assert len(alerts) == 1 and "Manage Messages" in alerts[0][0] and alerts[0][1] == 111
    assert bot.post_locks.held.get(POST, 201) == []


async def test_a_message_already_gone_is_still_held(bot, world):
    await lock(world)
    message = world.message(world.channels[POST], person(world, 201), "hello")
    message.raise_on["delete"] = not_found()
    assert await bot.post_locks.enforce(message)
    assert [m.text for m in bot.post_locks.held.get(POST, 201)] == ["hello"]


async def test_a_failing_control_answers_the_user(bot, world, monkeypatch):
    _, view = await open_panel(world, 206)
    interaction = world.interaction(person(world, 206), world.channels[POST])
    await view.on_error(interaction, RuntimeError("boom"), view.children[0])
    assert interaction.last.ephemeral and interaction.last.content.startswith("❌ Something went wrong")


async def test_an_expired_panel_loses_its_controls(bot, world):
    opened, view = await open_panel(world, 206)
    await view.on_timeout()
    assert opened.last.kind == "edit" and opened.last.extra["view"] is None and "expired" in opened.last.content


# --- clean-up and storage ---

async def test_taking_a_forum_off_the_list_unlocks_its_posts(bot, world):
    await lock(world)
    _, view = await open_panel(world, 205)
    pressed = await press(world, 205, item(view, discord.ui.ChannelSelect), [world.channels[OTHER_FORUM]])
    assert "Unlocked 1 post(s)" in pressed.last.content
    assert notices(world) == [] and not (await say(world, 201, "hello")).deleted
    assert bot.post_locks.store.post(111, POST) is None


async def test_deleted_posts_forums_and_left_servers_are_forgotten(bot, world):
    store = bot.post_locks.store
    store.lock(111, FORUM, POST)
    store.lock(111, FORUM, 6002)
    forget.forget_channel(bot, 111, POST)
    assert store.post(111, POST) is None and store.post(111, 6002) is not None
    forget.forget_channel(bot, 111, FORUM)
    assert store.post(111, 6002) is None and store.forums(111) == []
    store.set_forums(111, [FORUM])
    forget.forget_guild(bot, 111)
    assert 111 not in store.known_guilds() and "111" not in json.loads(store.path.read_text())


async def test_the_file_round_trips_and_skips_bad_entries(data_dir):
    store = PostLockStore()
    assert store.dump() == PostLockStore().dump()
    assert store.lock_of(111, 3901).users == {201, 203} and store.lock_of(111, 3903) is None
    raw = json.loads(store.path.read_text())
    raw["111"]["posts"]["oops"] = {"forum": 3900}
    raw["111"]["posts"]["3904"] = {"locked": True}  # no forum
    raw["111"]["posts"]["3905"] = {"forum": 3900, "locked": "yes", "users": [1, "x"]}
    store.path.write_text(json.dumps(raw))
    loaded = PostLockStore()
    assert loaded.lock_of(111, 3901) is not None and loaded.post(111, 3904) is None
    assert not loaded.post(111, 3905).locked and loaded.post(111, 3905).users == {1}
    assert list(data_dir.glob("post_locks.json.*.bad"))


async def test_servers_do_not_share_forums_or_locks(bot):
    store = bot.post_locks.store
    store.lock(111, FORUM, POST)
    assert store.forums(222) == [] and store.lock_of(222, POST) is None
    with pytest.raises(ValueError):
        store.lock(222, FORUM, POST)


async def test_a_post_with_nothing_set_leaves_no_entry(bot):
    store = bot.post_locks.store
    store.lock(111, FORUM, POST)
    store.unlock(111, POST)
    assert store.post(111, POST) is None
    store.pick(111, FORUM, POST, [], [])
    assert store.post(111, POST) is None
