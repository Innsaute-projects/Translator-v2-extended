"""Offline stand-ins for the discord.py objects the bot touches (task 4). API summary: tests/fakes/README.md.

Guild, channel, thread, member, user and message fakes subclass the real discord.py classes, so every `isinstance`
check in the bot passes and the real properties (`mention`, `jump_url`, `created_at`, `display_name`, `type`, ...)
run unchanged. Only methods that would reach Discord over HTTP are replaced; they record what was sent instead.
A real attribute the fakes never set raises AttributeError: that is a fake gap, not a bot bug.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import discord

BOT_USER_ID = 900
EPOCH = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
MAX_OPTION_CHARS = 6000  # Discord rejects longer string options before the bot sees them

# What an ordinary member may do in a channel (no manage_* permissions).
MEMBER_PERMISSIONS = discord.Permissions(
    view_channel=True, read_message_history=True, send_messages=True, send_messages_in_threads=True,
    add_reactions=True, embed_links=True, attach_files=True, use_application_commands=True,
    create_public_threads=True, use_external_emojis=True,
)
DM_PERMISSIONS = discord.Permissions.text() | discord.Permissions(view_channel=True)


# --- errors Discord would raise -----------------------------------------------------------------------------------

class _HTTPResponse:
    """The two attributes discord.HTTPException reads from an aiohttp response."""

    def __init__(self, status: int, reason: str):
        self.status, self.reason = status, reason


def http_error(status: int = 500, text: str = "fake HTTP error") -> discord.HTTPException:
    """The exception discord.py raises for an HTTP status: 403 Forbidden, 404 NotFound, 5xx DiscordServerError."""
    if status == 403:
        cls = discord.Forbidden
    elif status == 404:
        cls = discord.NotFound
    elif status >= 500:
        cls = discord.DiscordServerError
    else:
        cls = discord.HTTPException
    return cls(_HTTPResponse(status, text), text)


def forbidden(text: str = "Missing Permissions") -> discord.Forbidden:
    return http_error(403, text)


def not_found(text: str = "Unknown Message") -> discord.NotFound:
    return http_error(404, text)


def _raise_if_set(obj: Any, method: str) -> None:
    error = obj.raise_on.get(method)
    if error is not None:
        raise error


def _as_embeds(embed: Optional[discord.Embed], embeds: Optional[List[discord.Embed]]) -> List[discord.Embed]:
    if embed is not None and embeds is not None:
        raise TypeError("Cannot mix embed and embeds keyword arguments.")
    return [embed] if embed is not None else list(embeds or [])


def _check_payload(content: Optional[str], embeds: List[discord.Embed], allow_empty: bool = False) -> None:
    """Reject what Discord's API would reject (400 Invalid Form Body)."""
    problems = []
    if content is not None and len(str(content)) > 2000:
        problems.append(f"content is {len(str(content))} chars (max 2000)")
    if not allow_empty and not str(content or "").strip() and not embeds:
        problems.append("cannot send an empty message")
    if len(embeds) > 10:
        problems.append(f"{len(embeds)} embeds (max 10)")
    total = 0
    for embed in embeds:
        data = embed.to_dict()
        limits = [("title", data.get("title"), 256), ("description", data.get("description"), 4096),
                  ("author.name", (data.get("author") or {}).get("name"), 256),
                  ("footer.text", (data.get("footer") or {}).get("text"), 2048)]
        fields = data.get("fields", [])
        if len(fields) > 25:
            problems.append(f"{len(fields)} embed fields (max 25)")
        for index, item in enumerate(fields):
            for part, limit in (("name", 256), ("value", 1024)):
                text = str(item.get(part, ""))
                if not text.strip():
                    problems.append(f"fields[{index}].{part} is empty")
                limits.append((f"fields[{index}].{part}", text, limit))
        for name, text, limit in limits:
            if text is not None:
                total += len(str(text))
                if len(str(text)) > limit:
                    problems.append(f"embed {name} is {len(str(text))} chars (max {limit})")
    if total > 6000:
        problems.append(f"embeds total {total} chars (max 6000)")
    if problems:
        raise http_error(400, "Invalid Form Body: " + "; ".join(problems))


@dataclass
class Sent:
    """One thing the bot sent to Discord. `world.sent` holds them all, in order."""

    kind: str  # "message" (channel.send / reply), "dm", "response", "defer", "followup", "edit", "reaction", "delete"
    target: Any  # the channel, user, interaction or message it went to
    content: Optional[str] = None
    embeds: List[discord.Embed] = field(default_factory=list)
    ephemeral: Optional[bool] = None  # as the user sees it (a first followup after defer() inherits the defer's flag)
    message: Optional["FakeMessage"] = None  # the message it created in a channel, if any
    extra: Dict[str, Any] = field(default_factory=dict)  # other keyword arguments, e.g. requested_ephemeral

    @property
    def embed(self) -> Optional[discord.Embed]:
        return self.embeds[0] if self.embeds else None

    @property
    def text(self) -> str:
        """Content plus every embed's author, title, description, field names/values and footer, for `in` checks."""
        parts = [self.content or ""]
        for embed in self.embeds:
            data = embed.to_dict()
            parts += [(data.get("author") or {}).get("name", ""), data.get("title", ""), data.get("description", "")]
            parts += [f"{f.get('name', '')}: {f.get('value', '')}" for f in data.get("fields", [])]
            parts.append((data.get("footer") or {}).get("text", ""))
        return "\n".join(p for p in parts if p)


class FakeState:
    """Stands in for discord.py's ConnectionState: only `user` (the bot's own user) is real."""

    def __init__(self, world: "Any"):
        self.world = world
        self.user: Optional[FakeUser] = None

    @property
    def self_id(self) -> Optional[int]:
        return self.user.id if self.user else None


# --- users and members --------------------------------------------------------------------------------------------

class FakeUser(discord.User):
    """A discord.User. `send()` (a DM) is recorded in `dms` and `world.sent`."""

    def __init__(self, world: Any, id: int, name: str, *, bot: bool = False):
        self.world = world
        self._state = world.state
        self.id, self.name, self.global_name, self.discriminator = id, name, None, "0"
        self.bot, self.system = bot, False
        self._avatar = self._banner = self._accent_colour = None
        self._public_flags = 0
        self._avatar_decoration_data = self._primary_guild = self._collectibles = None
        self.dms: List[Sent] = []
        self.raise_on: Dict[str, BaseException] = {}

    async def send(self, content: Optional[str] = None, *, embed=None, embeds=None, **kwargs: Any) -> None:
        _raise_if_set(self, "send")
        embeds = _as_embeds(embed, embeds)
        _check_payload(content, embeds)
        sent = Sent("dm", self, None if content is None else str(content), embeds, extra=kwargs)
        self.dms.append(sent)
        self.world.sent.append(sent)
        return None  # fake gap: a real DM returns the Message

    def __repr__(self) -> str:
        return f"<FakeUser id={self.id} name={self.name!r} bot={self.bot}>"


class FakeMember(discord.Member):
    """A discord.Member wrapping a FakeUser (id, name, bot, mention and display_name come from the real properties)."""

    def __init__(self, guild: "FakeGuild", user: FakeUser, *, nick: Optional[str] = None,
                 permissions: Optional[discord.Permissions] = None):
        self._user, self._state, self.guild, self.nick = user, user._state, guild, nick
        self._avatar = self._banner = None
        self.joined_at, self.premium_since, self.timed_out_until = EPOCH, None, None
        self.activities, self.pending, self._flags = (), False, 0
        self._permissions = None
        self._roles = discord.utils.SnowflakeList([])  # role ids; world.role(guild, id, members=) adds them
        self._avatar_decoration_data = None
        self.base_permissions = permissions or MEMBER_PERMISSIONS  # server-wide; channels may override

    @property
    def guild_permissions(self) -> discord.Permissions:
        if self.guild.owner_id == self.id or self.base_permissions.administrator:
            return discord.Permissions.all()
        return discord.Permissions(self.base_permissions.value)

    async def send(self, content: Optional[str] = None, **kwargs: Any) -> None:
        return await self._user.send(content, **kwargs)

    def __repr__(self) -> str:
        return f"<FakeMember id={self.id} name={self.name!r} guild={self.guild.id} bot={self.bot}>"


# --- guilds, channels, threads ------------------------------------------------------------------------------------

class FakeGuild(discord.Guild):
    """A discord.Guild. The real get_member / get_channel / get_channel_or_thread / me / owner work on its caches."""

    def __init__(self, world: Any, id: int, name: str, owner_id: Optional[int]):
        self.world = world
        self._state = world.state
        self.id, self.name, self.owner_id, self.unavailable = id, name, owner_id, False
        self._members: Dict[int, FakeMember] = {}
        self._channels: Dict[int, FakeTextChannel] = {}
        self._threads: Dict[int, FakeThread] = {}
        self._roles: Dict[int, Any] = {}
        self.archived_threads: Dict[int, FakeThread] = {}  # not cached: only fetch_channel finds them
        self.raise_on: Dict[str, BaseException] = {}

    async def fetch_channel(self, channel_id: int, /) -> Any:
        _raise_if_set(self, "fetch_channel")
        channel = self.get_channel_or_thread(channel_id) or self.archived_threads.get(channel_id)
        if channel is None:
            raise not_found("Unknown Channel")
        return channel

    async def fetch_member(self, member_id: int, /) -> FakeMember:
        _raise_if_set(self, "fetch_member")
        member = self.get_member(member_id)
        if member is None:
            raise not_found("Unknown Member")
        return member

    def __repr__(self) -> str:
        return f"<FakeGuild id={self.id} name={self.name!r}>"


class _FakeMessageable:
    """History, sending and permissions shared by FakeTextChannel and FakeThread (they override discord.py's)."""

    __slots__ = ()

    def _init_fake(self, world: Any) -> None:
        self.world = world
        self.messages: List[FakeMessage] = []  # the channel's history, oldest first (deleted ones removed)
        self.sent: List[Sent] = []  # what the bot posted here
        self.overrides: Dict[int, discord.Permissions] = {}  # member id -> that member's permissions here
        self.raise_on: Dict[str, BaseException] = {}  # method name -> exception it raises (send, fetch_message, history)

    async def send(self, content: Optional[str] = None, *, embed=None, embeds=None, reference=None,
                   **kwargs: Any) -> "FakeMessage":
        _raise_if_set(self, "send")
        embeds = _as_embeds(embed, embeds)
        _check_payload(content, embeds)
        if isinstance(reference, discord.Message):
            reference = reference.to_reference()
        author = self.guild.me if self.guild is not None else self.world.bot_user
        message = self.world.message(self, author, "" if content is None else str(content), embeds=embeds,
                                     reference=reference)
        sent = Sent("message", self, None if content is None else str(content), embeds, message=message, extra=kwargs)
        self.sent.append(sent)
        self.world.sent.append(sent)
        return message

    async def fetch_message(self, id: int, /) -> "FakeMessage":
        _raise_if_set(self, "fetch_message")
        for message in self.messages:
            if message.id == id:
                return message
        raise not_found("Unknown Message")

    def get_partial_message(self, message_id: int, /) -> Any:
        found = next((m for m in self.messages if m.id == message_id), None)
        return found if found is not None else _GoneMessage(self, message_id)

    async def history(self, *, limit: Optional[int] = 100, before: Any = None, after: Any = None,
                      around: Any = None, oldest_first: Optional[bool] = None):
        """Like discord.py: newest first, unless `after` is given (then oldest first). Bounds are exclusive."""
        _raise_if_set(self, "history")
        if around is not None:
            raise NotImplementedError("fake gap: history(around=...)")
        low, high = _snowflake(after, high=True), _snowflake(before, high=False)
        if oldest_first is None:
            oldest_first = after is not None
        found = [m for m in self.messages if (low is None or m.id > low) and (high is None or m.id < high)]
        found.sort(key=lambda m: m.id, reverse=not oldest_first)
        for message in found[:limit] if limit is not None else found:
            yield message

    def permissions_for(self, obj: Any, /) -> discord.Permissions:
        if obj.id in self.overrides:
            return discord.Permissions(self.overrides[obj.id].value)
        if isinstance(obj, discord.Member) and obj.guild_permissions.administrator:
            return discord.Permissions.all()
        base = getattr(obj, "base_permissions", MEMBER_PERMISSIONS)
        return discord.Permissions(base.value)


def _snowflake(value: Any, high: bool) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return discord.utils.time_snowflake(value, high=high)
    return value.id


class FakeTextChannel(_FakeMessageable, discord.TextChannel):
    """A discord.TextChannel (so also discord.abc.Messageable and discord.abc.GuildChannel)."""

    def __init__(self, world: Any, guild: FakeGuild, id: int, name: str):
        self._state, self.guild, self.id, self.name = world.state, guild, id, name
        self.topic, self.nsfw, self.category_id, self.position, self.slowmode_delay = None, False, None, 0, 0
        self._overwrites, self._type, self.last_message_id = [], discord.ChannelType.text.value, None
        self.default_auto_archive_duration, self.default_thread_slowmode_delay = 1440, 0
        self._init_fake(world)

    def __repr__(self) -> str:
        return f"<FakeTextChannel id={self.id} name={self.name!r} guild={self.guild.id}>"


class FakeForum(discord.ForumChannel):
    """A discord.ForumChannel: no messages of its own, only posts (FakeThreads under it)."""

    def __init__(self, world: Any, guild: FakeGuild, id: int, name: str):
        self.world = world
        self._state, self.guild, self.id, self.name = world.state, guild, id, name
        self._type, self._overwrites, self.category_id, self.position = discord.ChannelType.forum.value, [], None, 0
        self.overrides: Dict[int, discord.Permissions] = {}  # member id -> that member's permissions here

    permissions_for = _FakeMessageable.permissions_for

    def __repr__(self) -> str:
        return f"<FakeForum id={self.id} name={self.name!r} guild={self.guild.id}>"


class FakeThread(_FakeMessageable, discord.Thread):
    """A discord.Thread under a FakeTextChannel or FakeForum. `joined` holds the ids of members who joined it.

    Like the real class it has no get_member(); fetch_member() finds joined members only.
    """

    def __init__(self, world: Any, parent: FakeTextChannel, id: int, name: str, *, private: bool = False,
                 archived: bool = False, owner_id: Optional[int] = None):
        self._state, self.guild, self.id, self.name = world.state, parent.guild, id, name
        self.parent_id, self.owner_id = parent.id, owner_id
        self._type = discord.ChannelType.private_thread if private else discord.ChannelType.public_thread
        self._members, self.me = {}, None
        self.archived, self.locked, self.invitable, self.archiver_id = archived, False, True, None
        self.message_count = self.member_count = self.total_message_sent = self.slowmode_delay = 0
        self.last_message_id, self.auto_archive_duration, self.archive_timestamp = None, 1440, EPOCH
        self._created_at, self._flags, self._applied_tags = EPOCH, 0, []
        self.joined: set = set()
        self._init_fake(world)

    async def fetch_member(self, user_id: int, /) -> FakeMember:
        _raise_if_set(self, "fetch_member")
        if user_id not in self.joined:
            raise not_found("Unknown Member")
        return self.guild.get_member(user_id)  # fake gap: the real call returns a ThreadMember

    def permissions_for(self, obj: Any, /) -> discord.Permissions:
        if obj.id in self.overrides:
            return discord.Permissions(self.overrides[obj.id].value)
        parent = self.guild.get_channel(self.parent_id)
        return parent.permissions_for(obj) if parent is not None else super().permissions_for(obj)

    def __repr__(self) -> str:
        return f"<FakeThread id={self.id} name={self.name!r} parent={self.parent_id} type={self.type.name}>"


class _GoneMessage:
    """What get_partial_message() returns for an id that isn't (or is no longer) in the channel."""

    def __init__(self, channel: Any, id: int):
        self.channel, self.id = channel, id

    async def delete(self, *, delay: Optional[float] = None) -> None:
        raise not_found("Unknown Message")


class UnknownChannel:
    """bot.get_partial_messageable() for a channel id the world doesn't have: every message is gone."""

    def __init__(self, id: int):
        self.id = id

    def get_partial_message(self, message_id: int, /) -> _GoneMessage:
        return _GoneMessage(self, message_id)


# --- messages -----------------------------------------------------------------------------------------------------

class FakeMessage(discord.Message):
    """A discord.Message in a fake channel. `created_at` and `jump_url` are the real properties (id is a snowflake).

    `reply()` is the real one (it calls channel.send with a reference); add_reaction() and delete() are recorded.
    """

    def __init__(self, world: Any, channel: Any, author: Any, content: str, *, id: int,
                 embeds: Optional[List[discord.Embed]] = None, reference: Optional[discord.MessageReference] = None):
        self.world = world
        self._state, self.channel, self.guild, self.id = world.state, channel, getattr(channel, "guild", None), id
        self.author, self.content, self.embeds, self.reference = author, content, list(embeds or []), reference
        self.attachments, self.mentions, self.role_mentions, self.stickers, self.components = [], [], [], [], []
        self.reactions, self.message_snapshots = [], []
        self.mention_everyone = self.tts = self.pinned = False
        self.webhook_id = self.nonce = self.application = self.activity = self.application_id = None
        self.type, self.flags = discord.MessageType.default, discord.MessageFlags()
        self._edited_timestamp = self._thread = self._interaction = self._pinned_at = None
        self.interaction_metadata = self.role_subscription = self.position = self.poll = None
        self.call = self.purchase_notification = None
        self.deleted = False
        self.reactions_added: List[str] = []  # emoji the bot added, as strings
        self.raise_on: Dict[str, BaseException] = {}

    async def add_reaction(self, emoji: Any, /) -> None:
        _raise_if_set(self, "add_reaction")
        self.reactions_added.append(str(emoji))
        self.world.sent.append(Sent("reaction", self, str(emoji)))

    async def delete(self, *, delay: Optional[float] = None) -> None:
        """The bot deleting a message (no delete event is dispatched back to it)."""
        _raise_if_set(self, "delete")
        if self.deleted:
            raise not_found("Unknown Message")
        self.world.remove_message(self)
        self.world.sent.append(Sent("delete", self))

    def __repr__(self) -> str:
        return f"<FakeMessage id={self.id} channel={self.channel.id} author={self.author.id} content={self.content!r}>"
