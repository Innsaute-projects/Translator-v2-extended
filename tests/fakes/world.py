"""FakeDiscord: the fake world a bot is attached to, plus the helpers that feed it events and commands (task 4)."""
from __future__ import annotations

import asyncio
import copy
import datetime
import inspect
import typing
from typing import Any, Callable, Dict, Iterable, List, Optional

import discord
from discord import app_commands

from fakes.discord_fakes import (
    BOT_USER_ID, EPOCH, MAX_OPTION_CHARS, FakeForum, FakeGuild, FakeMember, FakeMessage, FakeState, FakeTextChannel,
    FakeThread, FakeUser, Sent, UnknownChannel, not_found,
)
from fakes.interactions import FakeInteraction

# The standard world mirrors fixtures/data (see tests/fakes/README.md for the table).
STANDARD_USERS = {100: "Owner", 201: "Ana", 202: "Ben", 203: "Chen", 204: "Dara", 205: "Mod", 206: "Frieda"}
STANDARD_GUILDS = {
    111: ("Alpha", {3000: "general", 3001: "translate-on", 3002: "translate-off"}, {3100: (3000, "alpha-thread")}),
    222: ("Beta", {4000: "general", 4001: "translate-on"}, {}),
    333: ("Gamma", {5000: "general"}, {}),
}
GUILD_OWNER_ID = 205  # owns every standard guild; also has administrator


class FakeDiscord:
    """Guilds, channels, members and messages, all recorded. Attach one bot with attach(bot)."""

    def __init__(self) -> None:
        self.state = FakeState(self)
        self.sent: List[Sent] = []  # everything the bot sent anywhere, in order
        self.users: Dict[int, FakeUser] = {}
        self.guilds: Dict[int, FakeGuild] = {}
        self.channels: Dict[int, Any] = {}  # every text channel and thread, by id (archived threads too)
        self.bot: Any = None
        self._clock = EPOCH
        self.model: Any = None  # the FakeModel passed to attach(); settle() waits for its requests in flight
        self._pre_start: set = set()
        self._baseline: set = set()
        self.bot_user = self.user(BOT_USER_ID, "TranslateBot", bot=True)
        self.state.user = self.bot_user

    # --- building the world ---

    def next_snowflake(self) -> int:
        """A fresh snowflake id; each one is one second later than the previous (so created_at increases)."""
        self._clock += datetime.timedelta(seconds=1)
        return discord.utils.time_snowflake(self._clock)

    def user(self, id: int, name: Optional[str] = None, *, bot: bool = False) -> FakeUser:
        """The user with this id (created on first use)."""
        if id not in self.users:
            self.users[id] = FakeUser(self, id, name or f"user{id}", bot=bot)
        return self.users[id]

    def guild(self, id: int, name: Optional[str] = None, *, owner_id: Optional[int] = None) -> FakeGuild:
        """A new guild; the bot is a member of it (guild.me)."""
        guild = FakeGuild(self, id, name or f"guild{id}", owner_id)
        self.guilds[id] = guild
        self.member(guild, BOT_USER_ID)
        return guild

    def member(self, guild: FakeGuild, user: Any, name: Optional[str] = None, *, admin: bool = False,
               nick: Optional[str] = None, bot: bool = False,
               permissions: Optional[discord.Permissions] = None) -> FakeMember:
        """Add a user (FakeUser or id) to a guild. admin=True gives the administrator permission."""
        if not isinstance(user, FakeUser):
            user = self.user(user, name, bot=bot)
        if admin:
            permissions = discord.Permissions(administrator=True)
        member = FakeMember(guild, user, nick=nick, permissions=permissions)
        guild._members[user.id] = member
        return member

    def text_channel(self, guild: FakeGuild, id: int, name: Optional[str] = None) -> FakeTextChannel:
        channel = FakeTextChannel(self, guild, id, name or f"channel{id}")
        guild._channels[id] = channel
        self.channels[id] = channel
        return channel

    def forum(self, guild: FakeGuild, id: int, name: Optional[str] = None) -> FakeForum:
        """A forum channel; its posts are thread(forum, id, owner_id=...)."""
        forum = FakeForum(self, guild, id, name or f"forum{id}")
        guild._channels[id] = forum
        self.channels[id] = forum
        return forum

    def role(self, guild: FakeGuild, id: int, name: Optional[str] = None, *, members: Iterable[int] = ()) -> discord.Role:
        """A role of the guild, given to `members` (user ids)."""
        role = discord.Role(guild=guild, state=self.state, data={
            "id": id, "name": name or f"role{id}", "permissions": "0", "position": 1, "color": 0,
            "colors": {"primary_color": 0}, "hoist": False, "managed": False, "mentionable": False, "flags": 0})
        guild._roles[id] = role
        for user_id in members:
            guild.get_member(user_id)._roles.add(id)
        return role

    def thread(self, parent: Any, id: int, name: Optional[str] = None, *, private: bool = False,
               archived: bool = False, members: Iterable[int] = (), owner_id: Optional[int] = None) -> FakeThread:
        """A thread under `parent` (a forum's post, when that is a forum) made by `owner_id`. Archived threads are not
        cached: only fetch_channel() finds them."""
        thread = FakeThread(self, parent, id, name or f"thread{id}", private=private, archived=archived, owner_id=owner_id)
        thread.joined.update(members)
        (parent.guild.archived_threads if archived else parent.guild._threads)[id] = thread
        self.channels[id] = thread
        return thread

    def message(self, channel: Any, author: Any, content: str = "", *, reply_to: Optional[FakeMessage] = None,
                embeds: Optional[List[discord.Embed]] = None, reference: Optional[discord.MessageReference] = None,
                id: Optional[int] = None) -> FakeMessage:
        """Put a message in a channel's history without telling the bot (use say() to dispatch on_message)."""
        if reply_to is not None:
            reference = reply_to.to_reference()
        message = FakeMessage(self, channel, author, content, id=id or self.next_snowflake(), embeds=embeds,
                              reference=reference)
        channel.messages.append(message)
        channel.messages.sort(key=lambda m: m.id)
        return message

    def remove_message(self, message: FakeMessage) -> None:
        message.deleted = True
        if message in message.channel.messages:
            message.channel.messages.remove(message)

    def interaction(self, user: Any, channel: Any = None, *,
                    permissions: Optional[discord.Permissions] = None) -> FakeInteraction:
        """An interaction by `user` (a FakeMember in a guild channel, a FakeUser in a DM when channel is None)."""
        return FakeInteraction(self, user, channel, permissions=permissions)

    def standard(self) -> "FakeDiscord":
        """Populate the world that matches fixtures/data (README.md has the table)."""
        for user_id, name in STANDARD_USERS.items():
            self.user(user_id, name)
        for guild_id, (name, channels, threads) in STANDARD_GUILDS.items():
            guild = self.guild(guild_id, name, owner_id=GUILD_OWNER_ID)
            for user_id in STANDARD_USERS if guild_id != 333 else (100, 205, 206):
                self.member(guild, user_id, admin=user_id == GUILD_OWNER_ID)
            for channel_id, channel_name in channels.items():
                self.text_channel(guild, channel_id, channel_name)
            for thread_id, (parent_id, thread_name) in threads.items():
                self.thread(self.channels[parent_id], thread_id, thread_name)
        return self

    def member_of(self, guild_id: int, user_id: int) -> FakeMember:
        member = self.guilds[guild_id].get_member(user_id)
        if member is None:
            raise KeyError(f"user {user_id} is not a member of guild {guild_id}")
        return member

    # --- the bot ---

    def attach(self, bot: Any, model: Any = None) -> Any:
        """Route the bot's Discord lookups (get_channel, fetch_channel, get_guild, ...) to this world.

        Only these lookups reach the world: code that reads Discord state another way (bot.guilds,
        bot._connection, ...) sees nothing until they are added here. `model` lets settle() see its requests.
        """
        self.bot, self.model = bot, model
        bot.get_channel = self.get_channel
        bot.fetch_channel = self.fetch_channel
        bot.get_partial_messageable = self.get_partial_messageable
        bot.get_guild = self.guilds.get
        bot.get_user = self.users.get
        bot.fetch_user = self.fetch_user
        return bot

    def get_channel(self, id: Optional[int]) -> Any:
        channel = self.channels.get(id)
        return None if channel is None or getattr(channel, "archived", False) else channel

    async def fetch_channel(self, id: int) -> Any:
        if id not in self.channels:
            raise not_found("Unknown Channel")
        return self.channels[id]

    async def fetch_user(self, id: int) -> FakeUser:
        if id not in self.users:
            raise not_found("Unknown User")
        return self.users[id]

    def get_partial_messageable(self, id: int, *, guild_id: Optional[int] = None, type: Any = None) -> Any:
        return self.channels.get(id) or UnknownChannel(id)

    async def start(self) -> None:
        """Run the bot's setup_hook (it starts the dispatcher and stats loops) as discord.py does at login.

        Its command sync fails offline (no application id) and logs that; nothing is sent anywhere.
        """
        self._pre_start = set(asyncio.all_tasks())
        await self.bot.setup_hook()
        self._baseline = set(asyncio.all_tasks())

    async def stop(self) -> None:
        """Close the bot, then cancel and await every task created since start() (loops, batch windows,
        dispatched calls, the fake model's connections), so nothing outlives the test."""
        await self.bot.close()
        current = asyncio.current_task()
        leftover = [t for t in asyncio.all_tasks() if t is not current and t not in self._pre_start]
        for task in leftover:
            task.cancel()
        await asyncio.gather(*leftover, return_exceptions=True)
        self._pre_start, self._baseline = set(), set()

    # --- events (each awaits the bot's handler directly, so an exception reaches the test;
    #     on Discord, discord.py would log it and carry on) ---

    async def say(self, channel: Any, author: Any, content: str, *, reply_to: Optional[FakeMessage] = None) -> FakeMessage:
        """A user posts a message: it lands in the history, then the bot's on_message runs."""
        message = self.message(channel, author, content, reply_to=reply_to)
        await self.bot.on_message(message)
        return message

    async def edit(self, message: FakeMessage, content: str) -> FakeMessage:
        """A user edits a message: on_message_edit(before, after) with `after` the same (updated) object."""
        before = copy.copy(message)
        message.content = content
        message._edited_timestamp = discord.utils.snowflake_time(self.next_snowflake())
        await self.bot.on_message_edit(before, message)
        return message

    async def delete(self, *messages: FakeMessage) -> None:
        """A user deletes messages (one: on_raw_message_delete; several: on_raw_bulk_message_delete)."""
        for message in messages:
            self.remove_message(message)
        channel = messages[0].channel
        data: Dict[str, Any] = {"channel_id": channel.id}
        if channel.guild is not None:
            data["guild_id"] = channel.guild.id
        if len(messages) == 1:
            await self.bot.on_raw_message_delete(discord.RawMessageDeleteEvent(dict(data, id=messages[0].id)))
        else:
            event = discord.RawBulkMessageDeleteEvent(dict(data, ids=[m.id for m in messages]))
            await self.bot.on_raw_bulk_message_delete(event)

    async def react(self, message: FakeMessage, member: Any, emoji: str = "\U0001F310") -> None:
        """`member` adds a reaction to `message`: on_raw_reaction_add with a real RawReactionActionEvent."""
        data: Dict[str, Any] = {"message_id": message.id, "channel_id": message.channel.id, "user_id": member.id,
                                "type": 0, "message_author_id": message.author.id}
        if message.guild is not None:
            data["guild_id"] = message.guild.id
        payload = discord.RawReactionActionEvent(data, discord.PartialEmoji.from_str(emoji), "REACTION_ADD")
        payload.member = member if isinstance(member, discord.Member) else None
        await self.bot.on_raw_reaction_add(payload)

    # --- commands ---

    def find_command(self, name: str, *, menu: bool = False) -> Any:
        """'stats', 'glossary add' (group subcommand) or, with menu=True, a context menu such as 'Translate'."""
        tree = self.bot.tree
        if menu:
            command = tree.get_command(name, type=discord.AppCommandType.message) or tree.get_command(
                name, type=discord.AppCommandType.user)
        else:
            parts = name.split()
            command = tree.get_command(parts[0])
            for part in parts[1:]:
                command = command.get_command(part) if command is not None else None
        if command is None:
            raise KeyError(f"no {'context menu' if menu else 'command'} named {name!r}")
        return command

    async def command(self, name: str, interaction: FakeInteraction, /, *, reraise: bool = True,
                      **options: Any) -> FakeInteraction:
        """Run a slash command's callback as Discord would after validating `options`.

        Choice options accept the plain value. If the callback raises, the tree's error handler answers the user
        (as in production), the exception is kept in interaction.error and re-raised unless reraise=False.
        """
        command = self.find_command(name)
        options = self._validated(command, options)
        return await self._invoke(command, interaction, reraise, (), options)

    async def context_menu(self, name: str, interaction: FakeInteraction, target: Any, *,
                           reraise: bool = True) -> FakeInteraction:
        """Run a context-menu command (e.g. 'Translate') on a message or member."""
        return await self._invoke(self.find_command(name, menu=True), interaction, reraise, (target,), {})

    async def autocomplete(self, name: str, option: str, interaction: FakeInteraction, current: str) -> List[Any]:
        """The choices an option's autocomplete callback offers while the user types `current`."""
        command = self.find_command(name)
        callback = command._params[option].autocomplete  # discord.py keeps the callback on the internal param
        if not callable(callback):
            raise KeyError(f"option {option!r} of {name!r} has no autocomplete")
        return await callback(interaction, current)

    async def _invoke(self, command: Any, interaction: FakeInteraction, reraise: bool, args: tuple,
                      options: Dict[str, Any]) -> FakeInteraction:
        interaction.command = command
        interaction.client = self.bot
        binding = getattr(command, "binding", None)
        try:
            if binding is not None:
                await command.callback(binding, interaction, *args, **options)
            else:
                await command.callback(interaction, *args, **options)
        except Exception as exc:
            interaction.error = exc
            error = exc if isinstance(exc, app_commands.AppCommandError) else app_commands.CommandInvokeError(command, exc)
            await self.bot.tree.on_error(interaction, error)
            if reraise:
                raise
        return interaction

    @staticmethod
    def _validated(command: Any, options: Dict[str, Any]) -> Dict[str, Any]:
        """Reject what Discord's client would not send; turn plain values into Choice objects where needed."""
        parameters = {p.name: p for p in command.parameters}
        unknown = set(options) - set(parameters)
        if unknown:
            raise TypeError(f"/{command.qualified_name} has no option(s) {sorted(unknown)}; it has {sorted(parameters)}")
        missing = [name for name, p in parameters.items() if p.required and name not in options]
        if missing:
            raise TypeError(f"/{command.qualified_name} needs option(s) {missing}")
        annotations = inspect.signature(command.callback).parameters
        result = dict(options)
        for name, value in options.items():
            parameter = parameters[name]
            if value is None:
                continue
            if parameter.choices and not isinstance(value, app_commands.Choice):
                match = next((c for c in parameter.choices if c.value == value or c.name == value), None)
                if match is None:
                    raise ValueError(f"{value!r} is not a choice of /{command.qualified_name} {name}")
                annotation = annotations[name].annotation
                is_choice = typing.get_origin(annotation) is app_commands.Choice or annotation is app_commands.Choice \
                    or "Choice" in str(annotation)
                result[name] = match if is_choice else match.value
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if parameter.min_value is not None and value < parameter.min_value:
                    raise ValueError(f"Discord rejects {name}={value} (min {parameter.min_value})")
                if parameter.max_value is not None and value > parameter.max_value:
                    raise ValueError(f"Discord rejects {name}={value} (max {parameter.max_value})")
            if isinstance(value, str) and len(value) > MAX_OPTION_CHARS:
                raise ValueError(f"Discord rejects a {len(value)}-char {name} (max {MAX_OPTION_CHARS})")
        return result

    # --- waiting ---

    async def until(self, predicate: Callable[[], Any], timeout: float = 3.0, what: str = "") -> Any:
        """Poll `predicate` (while the bot's tasks run) until it returns something truthy; fail after `timeout`."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            value = predicate()
            if value:
                return value
            if loop.time() > deadline:
                raise AssertionError(f"timed out after {timeout}s waiting for {what or predicate}")
            await asyncio.sleep(0.005)

    async def settle(self, quiet: float = 0.05, timeout: float = 5.0) -> None:
        """Wait until, for `quiet` seconds, no task newer than start() runs and the attached model has no request
        in flight. The fake model server's own connection tasks are ignored (keep-alive would hold them open).
        The dispatcher loop itself is not watched: work it holds while waiting for a key counts as idle.
        """
        loop = asyncio.get_running_loop()
        deadline, quiet_since = loop.time() + timeout, None
        current = asyncio.current_task()
        while True:
            busy: List[Any] = [t for t in asyncio.all_tasks() if t is not current and t not in self._baseline
                               and not t.done() and not _is_model_server_task(t)]
            if self.model is not None and self.model.in_flight:
                busy.append(f"{self.model.in_flight} model request(s) in flight")
            now = loop.time()
            if busy:
                quiet_since = None
                if now > deadline:
                    raise AssertionError(f"still busy after {timeout}s: {[getattr(t, 'get_coro', lambda: t)() for t in busy]}")
            elif quiet_since is None:
                quiet_since = now
            elif now - quiet_since >= quiet:
                return
            await asyncio.sleep(0.005)

    # --- reading what was sent ---

    def sent_to(self, target: Any, kind: Optional[str] = None) -> List[Sent]:
        """Everything the bot sent to one channel, user or interaction (optionally of one kind)."""
        return [s for s in self.sent if s.target is target and (kind is None or s.kind == kind)]


def _is_model_server_task(task: asyncio.Task) -> bool:
    """aiohttp's server-side connection and request tasks (the fake model's side, not the bot's)."""
    code = getattr(task.get_coro(), "cr_code", None)
    return code is not None and code.co_filename.replace("\\", "/").endswith("aiohttp/web_protocol.py")
