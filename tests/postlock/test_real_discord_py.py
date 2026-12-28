"""/postlock through the real discord.py: gateway payloads in, HTTP requests out (task 48). Only the network is cut off:
`Wire` answers the two places discord.py sends requests from. The other tests use tests/fakes, which can't show that
the views dispatch, that the menus resolve their values or that the calls have the arguments discord.py accepts."""
import asyncio
import itertools

import discord
import pytest
from discord.webhook import async_ as webhook_async

BOT, OP, STRANGER, ADMIN = 900, 206, 201, 205
GUILD, FORUM, POST = 111, 6000, 6001
APPLICATION = 42


def user(id):
    return {"id": str(id), "username": f"user{id}", "discriminator": "0", "global_name": None, "avatar": None, "bot": id == BOT}


def member(id):
    return {"user": user(id), "roles": [], "joined_at": "2026-01-01T00:00:00+00:00", "deaf": False, "mute": False, "flags": 0}


def thread(archived=False):
    return {"id": str(POST), "type": 11, "name": "Radiance", "guild_id": str(GUILD), "parent_id": str(FORUM),
            "owner_id": str(OP), "message_count": 1, "member_count": 1, "flags": 0, "applied_tags": [],
            "thread_metadata": {"archived": archived, "auto_archive_duration": 1440, "locked": False,
                                "archive_timestamp": "2026-12-24T00:00:00+00:00"}}


PANEL = 5  # the id of the panel's message: Discord keeps it when the panel is edited


class Wire:
    """Records every request as (method, path, json body) and answers it; delivers gateway events and interactions."""

    def __init__(self, bot):
        self.bot, self.state = bot, bot._connection
        self.requests = []
        self.ids = itertools.count(1_000_000)
        self.messages = {}
        self.answer_delay = self.edit_delay = 0.0  # seconds Discord takes to take a press, and to edit the panel
        self.next_edits = []  # the delays of the next edits, before edit_delay applies again

    def message(self, id, author, content, components=()):
        data = {
            "id": str(id), "channel_id": str(POST), "guild_id": str(GUILD), "author": user(author), "content": content,
            "timestamp": "2026-12-24T00:00:00+00:00", "edited_timestamp": None, "tts": False, "mention_everyone": False,
            "mentions": [], "mention_roles": [], "attachments": [], "embeds": [], "pinned": False, "type": 0,
            "components": list(components), "flags": 0,
        }
        self.messages[id] = data
        return data

    async def http(self, route, *, files=None, form=None, **kwargs):
        body = kwargs.get("json")
        if form and body is None:
            body = form
        self.requests.append((route.method, route.path, body))
        if route.method == "POST" and route.path == "/channels/{channel_id}/messages":
            data = self.message(next(self.ids), BOT, body["content"], body.get("components", ()))
            self.state.parse_message_create(dict(data, member={k: v for k, v in member(BOT).items() if k != "user"}))
            return data
        if route.method == "GET" and route.path == "/channels/{channel_id}":
            return thread()
        if route.method == "GET" and route.path == "/channels/{channel_id}/messages/{message_id}":
            return self.messages[int(route.url.rsplit("/", 1)[-1])]
        return None

    async def webhook(self, route, session=None, *, payload=None, multipart=None, **kwargs):
        if route.path.endswith("/callback"):
            await asyncio.sleep(self.answer_delay)
        else:
            await asyncio.sleep(self.next_edits.pop(0) if self.next_edits else self.edit_delay)
        self.requests.append((route.method, route.path, payload))
        if route.path.endswith("/callback"):
            return {"interaction": {"id": "1", "type": 3, "response_message_id": str(PANEL),
                                    "response_message_loading": False, "response_message_ephemeral": True},
                    "resource": {"type": payload["type"]}}
        id = PANEL if route.path.endswith("/@original") else next(self.ids)
        return self.message(id, BOT, (payload or {}).get("content") or "", (payload or {}).get("components") or ())

    async def settled(self):
        await asyncio.sleep(0.1 + 3 * (self.answer_delay + self.edit_delay))

    async def say(self, author, content):
        id = next(self.ids)
        data = dict(self.message(id, author, content), member={k: v for k, v in member(author).items() if k != "user"})
        self.state.parse_message_create(data)
        await self.settled()
        return id

    async def interact(self, author, type, data, *, message=None, permissions=0):
        payload = {
            "id": str(next(self.ids)), "application_id": str(APPLICATION), "type": type, "token": "t", "version": 1,
            "guild_id": str(GUILD), "guild": {"id": str(GUILD), "features": [], "locale": "en-US"},
            "channel": {"id": str(POST), "type": 11}, "member": dict(member(author), permissions=str(permissions)),
            "app_permissions": str(discord.Permissions.all().value), "locale": "en-US", "guild_locale": "en-US",
            "attachment_size_limit": 1, "entitlements": [], "authorizing_integration_owners": {}, "context": 0, "data": data,
        }
        if message is not None:
            payload["message"] = message
        start = len(self.requests)
        self.state.parse_interaction_create(payload)
        await self.settled()
        return self.requests[start:]

    async def command(self, author):
        return await self.interact(author, 2, {"id": "77", "name": "postlock", "type": 1})


@pytest.fixture
async def wire(make_bot, monkeypatch):
    bot = make_bot()
    wire = Wire(bot)
    wire.deleted_ids = []
    await bot._async_setup_hook()
    wire.state.user = discord.ClientUser(state=wire.state, data=user(BOT))
    wire.state.application_id = APPLICATION
    monkeypatch.setattr(bot.http, "request", wire.http)
    monkeypatch.setattr(webhook_async.AsyncWebhookAdapter, "request", lambda self, route, session=None, **kw: wire.webhook(route, session, **kw))
    real_delete = bot.http.delete_message

    def delete_message(channel_id, message_id, **kwargs):
        wire.deleted_ids.append(message_id)
        return real_delete(channel_id, message_id, **kwargs)
    monkeypatch.setattr(bot.http, "delete_message", delete_message)
    everyone = {"id": str(GUILD), "name": "@everyone", "permissions": str(discord.Permissions(
        view_channel=True, send_messages=True, send_messages_in_threads=True).value), "position": 0, "color": 0,
        "colors": {"primary_color": 0}, "hoist": False, "managed": False, "mentionable": False, "flags": 0}
    tester = dict(everyone, id="7000", name="tester", permissions="0", position=1)
    wire.state._add_guild_from_data({
        "id": str(GUILD), "name": "Alpha", "owner_id": str(ADMIN), "roles": [everyone, tester], "emojis": [], "stickers": [],
        "features": [], "member_count": 4, "members": [member(i) for i in (BOT, OP, STRANGER, ADMIN)], "presences": [],
        "channels": [{"id": str(FORUM), "type": 15, "name": "extensions-sharing", "position": 0, "permission_overwrites": [],
                      "available_tags": [], "parent_id": None, "flags": 0}],
        "threads": [thread()],
        "voice_states": [], "stage_instances": [], "guild_scheduled_events": [], "soundboard_sounds": [],
        "verification_level": 0, "default_message_notifications": 0, "explicit_content_filter": 0, "mfa_level": 0,
        "nsfw_level": 0, "premium_tier": 0, "preferred_locale": "en-US", "system_channel_flags": 0,
        "premium_progress_bar_enabled": False, "afk_timeout": 0,
    })
    wire.state._ready_task = None
    bot._ready = asyncio.Event()
    bot.add_view(bot.post_locks.notice_view())  # setup_hook does this; its other work needs a login
    bot.post_locks.store.set_forums(GUILD, [FORUM])
    yield wire
    for task in list(bot._background):
        task.cancel()


def component(payload, type):
    """The first component of that type in a sent message body."""
    return next(c for row in payload["components"] for c in row["components"] if c["type"] == type)


async def test_lock_delete_and_give_back(wire):
    # The command opens the private panel.
    [(method, path, body)] = await wire.command(OP)
    assert method == "POST" and path.endswith("/callback") and body["data"]["flags"] == 64
    lock_button = component(body["data"], 2)
    assert lock_button["label"] == "Lock this post"
    panel = wire.message(PANEL, BOT, body["data"]["content"], body["data"]["components"])

    # Its button locks the post: acknowledged first, then the notice, then the panel is shown anew.
    sent = await wire.interact(OP, 3, {"component_type": 2, "custom_id": lock_button["custom_id"]}, message=panel)
    assert [(m, p.rsplit("/", 1)[-1]) for m, p, _ in sent] == [("POST", "callback"), ("POST", "messages"), ("PATCH", "@original")]
    assert sent[0][2]["type"] == 6
    notice = sent[1][2]
    assert notice["flags"] & 4096  # silent: followers of the post are not notified
    assert "This post is locked" in notice["content"] and notice["allowed_mentions"] == {"parse": []}
    assert component(sent[2][2], 2)["label"] == "Unlock this post"
    notice_id = wire.bot.post_locks.store.lock_of(GUILD, POST).notice
    assert component(wire.messages[notice_id], 2)["custom_id"] == "postlock:show"

    # The creator talks, a stranger doesn't; the notice was buried, so it moves down.
    kept = await wire.say(OP, "here is the alpha build")
    gone = await wire.say(STRANGER, "bro it doesn't work")
    assert wire.deleted_ids == [gone, notice_id] and kept not in wire.deleted_ids

    # The notice's button gives the stranger their text back, privately.
    newest = wire.messages[wire.bot.post_locks.store.lock_of(GUILD, POST).notice]
    assert int(newest["id"]) > notice_id
    sent = await wire.interact(STRANGER, 3, {"component_type": 2, "custom_id": "postlock:show"}, message=newest)
    assert sent[0][2]["data"]["flags"] == 64
    assert (sent[1][2]["content"], sent[1][2]["flags"] & 64) == ("bro it doesn't work", 64)

    # discord.py holds the panel and the one notice button of startup, not one more per notice posted.
    assert set(wire.state._view_store._views) == {None, PANEL}


async def test_the_people_menu_takes_people_and_roles(wire):
    [(_, _, body)] = await wire.command(OP)
    panel = wire.message(PANEL, BOT, "", body["data"]["components"])
    menu = component(body["data"], 7)
    roles = {"7000": {"id": "7000", "name": "tester", "permissions": "0", "position": 1, "color": 0,
                      "colors": {"primary_color": 0}, "hoist": False, "managed": False, "mentionable": False, "flags": 0}}
    bare = {k: v for k, v in member(STRANGER).items() if k != "user"}
    sent = await wire.interact(OP, 3, {
        "component_type": 7, "custom_id": menu["custom_id"], "values": [str(STRANGER), "7000"],
        "resolved": {"users": {str(STRANGER): user(STRANGER)}, "members": {str(STRANGER): dict(bare, permissions="0")}, "roles": roles},
    }, message=panel)
    state = wire.bot.post_locks.store.post(GUILD, POST)
    assert (state.users, state.roles) == ({STRANGER}, {7000})
    assert component(sent[-1][2], 7)["default_values"] == [{"id": STRANGER, "type": "user"}, {"id": 7000, "type": "role"}]


async def test_the_forum_menu_takes_forums(wire):
    wire.bot.post_locks.store.set_forums(GUILD, [])
    [(_, _, body)] = await wire.command(ADMIN)
    assert body["data"]["flags"] == 64 and "none yet" in body["data"]["content"]
    panel = wire.message(PANEL, BOT, "", body["data"]["components"])
    menu = component(body["data"], 8)
    sent = await wire.interact(ADMIN, 3, {
        "component_type": 8, "custom_id": menu["custom_id"], "values": [str(FORUM)],
        "resolved": {"channels": {str(FORUM): {"id": str(FORUM), "name": "extensions-sharing", "type": 15, "permissions": "0"}}},
    }, message=panel)
    assert wire.bot.post_locks.store.forums(GUILD) == [FORUM]
    assert component(sent[-1][2], 2)["label"] == "Lock this post"  # the post can be locked now


async def test_an_archived_post_that_left_the_cache_stays_locked(wire):
    """discord.py drops archived threads from its cache; the message that reopens one may arrive before the thread does."""
    wire.bot.post_locks.store.lock(GUILD, FORUM, POST)
    wire.state.parse_thread_update(thread(archived=True))
    assert wire.bot.get_channel(POST) is None
    gone = await wire.say(STRANGER, "necro-posting")
    kept = await wire.say(OP, "still my post")
    assert gone in wire.deleted_ids and kept not in wire.deleted_ids


def press(wire, author, body, type, **data):
    """Press or fill in the control of that type on a shown panel, without waiting for the outcome."""
    control = component(body, type)
    return asyncio.create_task(wire.interact(
        author, 3, {"component_type": type, "custom_id": control["custom_id"], **data}, message=wire.message(PANEL, BOT, "", body["components"])))


def chosen_person(id):
    bare = {k: v for k, v in member(id).items() if k != "user"}
    return {"values": [str(id)], "resolved": {"users": {str(id): user(id)}, "members": {str(id): dict(bare, permissions="0")}}}


@pytest.mark.parametrize("gap", [0.0, 0.03, 0.07, 0.12])
async def test_two_quick_presses_both_count(wire, gap):
    [(_, _, body)] = await wire.command(OP)
    wire.answer_delay, wire.edit_delay = 0.05, 0.15  # the first press has shown its panel after 0.2 s
    first = press(wire, OP, body["data"], 2)
    await asyncio.sleep(gap)
    second = press(wire, OP, body["data"], 7, **chosen_person(STRANGER))
    await asyncio.gather(first, second)
    state = wire.bot.post_locks.store.post(GUILD, POST)
    assert state is not None and state.locked and state.users == {STRANGER}
    # what the panel shows in the end is the whole state, and its controls work
    last = [b for m, p, b in wire.requests if m == "PATCH"][-1]
    assert component(last, 2)["label"] == "Unlock this post" and component(last, 7)["default_values"]
    await press(wire, OP, last, 2)
    assert not wire.bot.post_locks.store.post(GUILD, POST).locked


async def test_a_slow_edit_never_overwrites_a_newer_panel(wire):
    [(_, _, body)] = await wire.command(OP)
    wire.next_edits, wire.edit_delay = [0.08, 0.01], 0.01
    await asyncio.gather(press(wire, OP, body["data"], 2), press(wire, OP, body["data"], 7, **chosen_person(STRANGER)))
    last = [b for m, p, b in wire.requests if m == "PATCH"][-1]
    assert component(last, 2)["label"] == "Unlock this post" and component(last, 7)["default_values"]


async def test_a_quick_press_never_empties_the_forum_list(wire):
    [(_, _, body)] = await wire.command(ADMIN)
    wire.answer_delay, wire.edit_delay = 0.05, 0.08
    first = press(wire, ADMIN, body["data"], 2)
    await asyncio.sleep(0.03)
    second = press(wire, ADMIN, body["data"], 8, values=[str(FORUM)], resolved={"channels": {
        str(FORUM): {"id": str(FORUM), "name": "extensions-sharing", "type": 15, "permissions": "0"}}})
    await asyncio.gather(first, second)
    assert wire.bot.post_locks.store.forums(GUILD) == [FORUM] and wire.bot.post_locks.store.lock_of(GUILD, POST)


async def test_only_the_panel_shown_last_expires(wire, set_constant):
    set_constant("PANEL_TIMEOUT_SECONDS", 0.6)
    [(_, _, body)] = await wire.command(OP)
    await asyncio.gather(press(wire, OP, body["data"], 2), press(wire, OP, body["data"], 7, **chosen_person(STRANGER)))
    assert set(wire.state._view_store._views) == {None, PANEL}
    await asyncio.sleep(0.9)
    expired = [b for m, p, b in wire.requests if m == "PATCH" and "expired" in (b.get("content") or "")]
    assert len(expired) == 1 and expired[0]["components"] == []
    assert set(wire.state._view_store._views) == {None}


@pytest.mark.parametrize("cached", [True, False])
async def test_a_new_post_locks_itself_at_its_first_message(wire, cached):
    """Discord announces the post, then its first message, which has the same id (W5-D12)."""
    wire.state._get_guild(GUILD)._threads.clear()
    wire.bot.post_locks.store.set_auto_forums(GUILD, [FORUM])
    if cached:
        wire.state.parse_thread_create(dict(thread(), newly_created=True))
        await wire.settled()
        assert wire.requests == []  # Discord refuses messages before the creator's first one
    first = dict(wire.message(POST, OP, "Radiance is out"), member={k: v for k, v in member(OP).items() if k != "user"})
    wire.state.parse_message_create(first)
    await wire.settled()
    [notice] = [body for method, path, body in wire.requests if method == "POST"]
    assert "This post is locked" in notice["content"] and f"<@{OP}>" in notice["content"] and notice["flags"] & 4096
    gone = await wire.say(STRANGER, "first!")
    assert wire.deleted_ids == [gone]


async def test_the_second_forum_menu_takes_forums(wire):
    [(_, _, body)] = await wire.command(ADMIN)
    menus = [c for row in body["data"]["components"] for c in row["components"] if c["type"] == 8]
    await wire.interact(ADMIN, 3, {
        "component_type": 8, "custom_id": menus[1]["custom_id"], "values": [str(FORUM)],
        "resolved": {"channels": {str(FORUM): {"id": str(FORUM), "name": "extensions-sharing", "type": 15, "permissions": "0"}}},
    }, message=wire.message(PANEL, BOT, "", body["data"]["components"]))
    assert wire.bot.post_locks.store.auto_forums(GUILD) == [FORUM]
