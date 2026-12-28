"""The TranslateBot class: the Discord client, its stores and caches, and the translation flow."""

import asyncio
import hashlib
import json
import os
import signal
import time
from dataclasses import replace
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import discord
from discord.ext import commands

from translatebot.config import (
    logger, IGNORED_USER_IDS, MAX_TRACKED_MESSAGES, STATS_SAVE_INTERVAL, DEFAULT_MODEL, POST_FAILURE_ALERT_INTERVAL,
    ON_DEMAND_COOLDOWN, REACTION_FAILURE_SECONDS, WATCHED_CHANNEL_IDS, MIGRATION_RETRY_DELAYS, GuildSettings,
)
from translatebot.text import build_language_detector, detect_foreign_language, _emoji_key, _nothing_to_translate, _truncate
from translatebot.cache import TranslationResult, TranslationCache, BoundedDict
from translatebot.stores.guild import GuildAuthStore, AutoTranslateStore, MuteStore, GlossaryStore, PostLockStore
from translatebot.stores.usage import StatsStore, CommandSyncStore, AskConfigStore
from translatebot.stores.guild_config import GuildConfigStore
from translatebot.context import (
    ContextMessage, author_name, channel_label, earlier_limit, gather_context, reply_quote,
)
from translatebot.api.parsing import TranslationItem, batch_budget
from translatebot.api.keys import ApiKey, normalize_endpoint, ApiKeyStore
from translatebot.api.client import TranslationAPIClient
from translatebot.bot.batching import PendingMessage, TranslationBatch, QueuedItem
from translatebot.bot.embeds import translation_embed, _followup
from translatebot.bot.post_lock import PostLocks

_THREAD_TYPES = (discord.ChannelType.public_thread, discord.ChannelType.private_thread, discord.ChannelType.news_thread)


def message_item(message: discord.Message, context: Sequence[ContextMessage] = (), reply_to: str = "",
                 earlier_ids: Optional[Tuple[int, ...]] = None) -> TranslationItem:
    """`message` as an item to translate, with `context` (the messages just before it, oldest first), the quote
    of the message it replies to and the ids of the messages before its context (TranslationItem.earlier_ids)."""
    return TranslationItem(
        message.content, author=author_name(message.author), reply_to=reply_to, context=tuple(context),
        message_id=message.id, channel_id=message.channel.id, channel=channel_label(message.channel),
        server=message.guild.name, earlier_ids=earlier_ids,
    )


async def translation_item(message: discord.Message, max_messages: int, count_gaps: bool = False) -> TranslationItem:
    """`message` as an item to translate with its context: the `max_messages` messages before it (the server's
    MAX_CONTEXT_MESSAGES) and, for a reply, the message it replies to. With `count_gaps` (an item that may share a
    batch transcript) the same one-page history fetch also takes the ids of the earlier_limit messages before the
    context, so a gap before it is counted with no Discord call when the batch is sent (decisions.md P8)."""
    extra = earlier_limit(max_messages) if count_gaps and max_messages > 0 else 0
    fetched = await gather_context(message, max_messages + extra)
    split = max(0, len(fetched) - max_messages)
    earlier_ids = tuple(msg.id for msg in fetched[:split]) if extra and fetched else None  # []: the fetch failed
    reply_to = await reply_quote(message, fetched)
    return message_item(message, [ContextMessage.of(msg) for msg in fetched[split:]], reply_to, earlier_ids)


class TranslateBot(commands.Bot):
    """The Discord client, its stores, and the translation flow.

    Auto-translation: on_message puts a foreign-language message in its channel's batch (_enqueue). When the batch
    window closes, _flush posts cached translations and queues the rest. _dispatch_loop sends the queue, packed per
    server, whenever an API key is free (_translate_queued), and _post_translations delivers the results.
    """

    # What everyone still waiting for a translation is told when the bot shuts down (decisions.md W3-7).
    _RESTARTING = "⚠️ The bot is restarting; try again in a minute."
    # Waits between the .env migration's tries at channels Discord could not resolve (about 30 s in all).
    _MIGRATION_RETRY_DELAYS: Tuple[float, ...] = MIGRATION_RETRY_DELAYS

    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

        self.keys = ApiKeyStore()
        self._import_env_api_key()
        self.api = TranslationAPIClient(self.keys, self.notify_log_channel)
        self.auth = GuildAuthStore()
        self.auto_translate = AutoTranslateStore()
        self.glossary = GlossaryStore()
        self.mute = MuteStore()
        self.post_locks = PostLocks(PostLockStore(), self._alert_post_failure)
        self.stats = StatsStore()
        self.ask_config = AskConfigStore()
        self.command_sync = CommandSyncStore()
        self.guild_config = GuildConfigStore()
        self.cache = TranslationCache()
        self.revision = 0  # the global part of revision_for(), bumped by bot-wide changes
        self._guild_revisions: Dict[int, int] = {}  # guild id -> the server part of revision_for()

        # In-memory state of the commands (user id -> ...), lost on restart.
        self.ask_history: Dict[int, List[Dict[str, str]]] = {}
        self.password_cooldowns: Dict[int, float] = {}
        self.range_cooldowns: Dict[int, float] = {}
        self.range_queue_size = 0
        self.range_queue_by_guild: Dict[int, int] = {}  # guild id -> range translations it has queued
        # user id -> time.monotonic() of their last on-demand translation (see claim_on_demand)
        self.on_demand_cooldowns: Dict[int, float] = {}

        # Translation pipeline: open batches per channel id, then one queue shared by all channels.
        self._batches: Dict[int, TranslationBatch] = {}
        self._queue: List[QueuedItem] = []
        # Per running flush: the requests it took out of a batch or the queue and has not queued yet (it awaits their
        # context), so _waiting_request still sees them.
        self._preparing: List[List[PendingMessage]] = []
        # Per running flush or translation call: the requests it still has to answer (shrinks as they are delivered),
        # so a failure tells only those, and close() tells them the bot is restarting.
        self._in_flight: List[List[PendingMessage]] = []
        self._closing = False
        self._queue_ready = asyncio.Event()
        self._background: Set[asyncio.Task] = set()
        # Message ids the bot remembers (bounded): publicly translated ones (-> the text translated, so edits
        # re-translate), reactions answered with "nothing to translate" (-> (config revision, text), so the answer
        # isn't repeated) and deleted ones (so late results are dropped). Posted translations are never deleted by the
        # bot (decisions.md W3-1).
        self._translated = BoundedDict(MAX_TRACKED_MESSAGES)
        self._reaction_noticed = BoundedDict(MAX_TRACKED_MESSAGES)
        self._reaction_inflight: Set[int] = set()
        # message id -> time.monotonic() of the last public failure answer to a reaction on it (see _answer_reaction)
        self._reaction_failures = BoundedDict(MAX_TRACKED_MESSAGES)
        self._deleted = BoundedDict(MAX_TRACKED_MESSAGES)
        # channel id (or ("translations channel", guild id)) -> time.monotonic() of its last post-failure alert
        # (see _alert_post_failure)
        self._post_failure_alerts: Dict[Any, float] = {}
        # message id -> the latest text of an edit held by its author's on-demand cooldown (see on_message_edit)
        self._held_edits: Dict[int, discord.Message] = {}
        self._watched_ignored_logged = False
        self._migrating = False  # an .env migration is running (on_ready may fire again meanwhile)

    def _import_env_api_key(self) -> None:
        """On the very first run (no api_keys.json yet), turn the single key from .env into key1."""
        url = (os.getenv("TRANSLATION_API_URL") or "").strip()
        if not self.keys.path.exists() and url:
            self.keys.add(ApiKey(
                "key1", normalize_endpoint(url), (os.getenv("TRANSLATION_API_KEY") or "").strip(),
                (os.getenv("TRANSLATION_MODEL") or DEFAULT_MODEL).strip(),
            ))
            logger.info("Imported the API key from .env as key1.")
        if not self.keys.keys:
            logger.warning("No API keys configured. Add one with /apikey add.")

    def _spawn(self, coroutine: Any) -> asyncio.Task:
        """Run `coroutine` in the background, keeping a reference so the task is not garbage-collected mid-run (and
        close() can cancel it)."""
        task = asyncio.create_task(coroutine)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    def settings_for(self, guild_id: Optional[int]) -> GuildSettings:
        """A snapshot of a server's effective settings (the global ones for None) and of its config revision. Take
        one per operation and pass it down: language, prompt, context size, cache revision and post all come from it."""
        return self.guild_config.settings_for(guild_id, self.revision_for(guild_id))

    def revision_for(self, guild_id: Optional[int]) -> Tuple[int, int]:
        """(global revision, the server's revision): cached translations made under another value are stale."""
        return (self.revision, self._guild_revisions.get(guild_id, 0) if guild_id is not None else 0)

    def bump_revision(self, guild_id: Optional[int] = None) -> None:
        """Mark cached translations stale (called when a setting or glossary that shapes translations changes).
        `guild_id` names the server whose change it is: only its translations go stale. None (a bot-wide change)
        makes every server's stale."""
        if guild_id is None:
            self.revision += 1
            logger.info("Config revision bumped to %d (cached translations are now stale)", self.revision)
            return
        self._guild_revisions[guild_id] = self._guild_revisions.get(guild_id, 0) + 1
        logger.info("Config revision of guild %s bumped to %d (its cached translations are now stale)",
                    guild_id, self._guild_revisions[guild_id])

    def claim_on_demand(self, user_id: int, cooldown: float) -> float:
        """The one per-user cooldown of on-demand translation. Returns 0.0 and charges it now when `user_id` may
        go ahead; otherwise the seconds still to wait (nothing is charged)."""
        now = time.monotonic()
        last = self.on_demand_cooldowns.get(user_id)
        if last is not None and now - last < cooldown:
            return cooldown - (now - last)
        self.on_demand_cooldowns[user_id] = now
        return 0.0

    async def notify_log_channel(self, text: str, guild_id: Optional[int] = None) -> bool:
        """Post an operator alert in a log channel, if one is set and reachable. True if it was sent; an alert that
        could not be posted is written to the console log as a warning, with its server id (most callers don't check).

        An alert about one server (`guild_id`) goes to that server's own LOG_CHANNEL_ID when it set one and the
        channel is one of its own; otherwise, like bot-wide alerts (API keys), to the global LOG_CHANNEL_ID.
        """
        channel = self._server_log_channel(guild_id) if guild_id is not None else None
        if channel is None:
            log_channel_id = self.settings_for(None).LOG_CHANNEL_ID
            channel = self.get_channel(log_channel_id) if log_channel_id else None
        if not isinstance(channel, discord.abc.Messageable):
            self._log_unposted_alert(text, guild_id, "no reachable log channel")
            return False
        embed = discord.Embed(description=_truncate(text, 4000), color=discord.Color.orange(), timestamp=discord.utils.utcnow())
        try:
            await channel.send(embed=embed)
        except discord.HTTPException as exc:
            self._log_unposted_alert(text, guild_id, f"posting in {getattr(channel, 'id', 'unknown')} failed: {exc}")
            return False
        return True

    @staticmethod
    def _log_unposted_alert(text: str, guild_id: Optional[int], reason: str) -> None:
        """An alert no log channel got goes to the console log instead (never to another channel)."""
        logger.warning("Log channel alert for %s not posted (%s): %s",
                       f"guild {guild_id}" if guild_id is not None else "the bot", reason, text)

    def _server_log_channel(self, guild_id: int) -> Optional[Any]:
        """The server's own log channel (its LOG_CHANNEL_ID override), if it is a reachable channel of that server."""
        settings = self.settings_for(guild_id)
        if settings.source("LOG_CHANNEL_ID") != "server" or not settings.LOG_CHANNEL_ID:
            return None
        channel = self.get_channel(settings.LOG_CHANNEL_ID)
        if not isinstance(channel, discord.abc.Messageable) or getattr(getattr(channel, "guild", None), "id", None) != guild_id:
            logger.warning("Log channel %s of guild %s is missing or not in that server; using the global one.",
                           settings.LOG_CHANNEL_ID, guild_id)
            return None
        return channel

    # --- lifecycle ---

    async def setup_hook(self):
        """Before login: build the language detector (in a thread: loading its models blocks), sync commands, take over
        the buttons of notices already posted in locked posts, start the dispatcher and the stats saver, close cleanly
        on SIGTERM."""
        await asyncio.to_thread(build_language_detector)
        self.add_view(self.post_locks.notice_view())
        await self._sync_commands()
        self._spawn(self._dispatch_loop())
        self._spawn(self._save_stats_loop())
        try:  # signal handlers are not available on every platform or loop (e.g. Windows)
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: self._spawn(self.close()))
        except (NotImplementedError, RuntimeError):
            pass

    def _command_fingerprint(self) -> str:
        """sha256 of exactly what tree.sync() would upload (subcommands, choices and permissions included)."""
        payloads = sorted(json.dumps(command.to_dict(self.tree), sort_keys=True) for command in self.tree.get_commands())
        return hashlib.sha256(json.dumps([self.application_id, payloads]).encode("utf-8")).hexdigest()

    async def _sync_commands(self) -> None:
        """Sync the global commands only when they changed since the last successful sync."""
        fingerprint = self._command_fingerprint()
        if fingerprint == self.command_sync.fingerprint:
            logger.info("Slash commands unchanged; skipping sync.")
            return
        try:
            synced = await self.tree.sync()
        except Exception as exc:
            logger.exception("Slash command sync failed; will retry on next start: %s", exc)
            return
        self.command_sync.fingerprint = fingerprint
        self.command_sync.save()
        logger.info("Synced %d slash commands.", len(synced))

    async def _save_stats_loop(self) -> None:
        """Stats change on every translation, so they are saved every STATS_SAVE_INTERVAL seconds, not on each change."""
        while True:
            await asyncio.sleep(STATS_SAVE_INTERVAL)
            self.stats.save_if_dirty()

    async def close(self) -> None:
        """Shut down cleanly: everyone still waiting for a translation (open batches, flushes, the queue, calls in
        flight) is told the bot is restarting (decisions.md W3-7), the background tasks (batch windows and flushes
        included) are cancelled, the API client's HTTP session is closed and unsaved stats are saved; then disconnect.
        From the start of close() nothing is queued or posted any more."""
        if not self._closing:
            self._closing = True
            waiting = self._all_waiting()
            current = asyncio.current_task()
            tasks = [task for task in self._background if task is not current]
            self._batches.clear()
            self._queue = []
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self._held_edits.clear()
            await self._tell_requesters(waiting, self._RESTARTING)
            await self.api.close()
            self.stats.save_if_dirty()
        await super().close()

    def _all_waiting(self) -> List[PendingMessage]:
        """Every request still waiting for its translation, each requester once (a request merged into another
        shares its requesters with it)."""
        groups = [batch.messages for batch in self._batches.values()] + self._preparing
        groups += [[pending for pending, _ in self._queue]] + self._in_flight
        seen: Set[int] = set()
        waiting: List[PendingMessage] = []
        for pending in (pending for group in groups for pending in group):
            interactions = [i for i in pending.interactions if id(i) not in seen]
            seen.update(id(i) for i in interactions)
            if interactions:
                waiting.append(PendingMessage(pending.message, interactions=interactions))
        return waiting

    async def on_ready(self):
        """Log the active configuration once connected, and run the one-time .env migration. on_ready fires again on
        every reconnect: one migration runs at a time, and none once `migrated_env` is set."""
        settings = self.settings_for(None)
        logger.info("Logged in as %s (id=%s)", self.user, self.user.id if self.user else "unknown")
        logger.info("Target language: %s | batch window: %ss | force emoji: %s | API keys: %d | authorized guilds: %d",
                    settings.TARGET_LANGUAGE, settings.BATCH_WINDOW_SECONDS,
                    settings.FORCE_TRANSLATE_EMOJI or "(disabled)", len(self.keys.keys), len(self.auth.guild_ids))
        if not self.guild_config.migrated_env:
            if self._migrating:
                return
            self._migrating = True
            try:
                await self._migrate_env()
            finally:
                self._migrating = False
        elif WATCHED_CHANNEL_IDS and not self._watched_ignored_logged:
            self._watched_ignored_logged = True
            logger.warning("WATCHED_CHANNEL_IDS is set in .env but ignored: use /autotranslate channel instead.")

    def _migrated(self) -> bool:
        """True once the one-time .env migration is done. Until then auto-translation and reactions do nothing, so no
        server translates under settings that are not migrated yet."""
        return self.guild_config.migrated_env

    async def _migrate_env(self) -> None:
        """Move what .env said per server into the servers it belongs to, once: WATCHED_CHANNEL_IDS
        (_watched_channels_plan) and the dedicated translations channel (GuildConfigStore.migrate_env, which also
        marks the migration done).

        Every channel is resolved before anything is written (_resolve_for_migration). Channels Discord could not
        resolve after the retries (about 30 s) are skipped; the global log channel is told which, so they can be set
        again by hand. The migration always completes in this one call.
        """
        delays = iter(self._MIGRATION_RETRY_DELAYS)  # one retry budget for the whole migration
        dedicated_id = self.guild_config.env_translations_channel()
        resolved, skipped = await self._resolve_for_migration(
            set(WATCHED_CHANNEL_IDS) | ({dedicated_id} if dedicated_id else set()), delays)
        listed = [resolved[channel_id] for channel_id in sorted(WATCHED_CHANNEL_IDS) if channel_id in resolved]
        plan, plan_skipped = await self._watched_channels_plan(listed, delays)
        self._apply_watched_channels_plan(plan)
        dedicated = resolved.get(dedicated_id) if dedicated_id else None
        self.guild_config.migrate_env(dedicated.guild.id if dedicated is not None else None)
        if skipped or plan_skipped:
            mentions = ", ".join(f"<#{channel_id}>" for channel_id in sorted(skipped + plan_skipped))
            await self.notify_log_channel(f"⚠️ The settings migration skipped these channels: {mentions}. Discord "
                                          "couldn't find them in time. Set them again with `/autotranslate` or `/config`.")

    async def _resolve_for_migration(self, channel_ids: Any, delays: Any) -> Tuple[Dict[int, Any], List[int]]:
        """The migration's channels by id, and the ids given up on. Each comes from the cache, else from Discord. A
        channel Discord says is gone (not found, or no access) is logged and left out. One that could not be
        resolved (another error, or its server is unavailable) is tried again after the next of `delays`, and given
        up on (logged as an error) when they run out."""
        resolved: Dict[int, Any] = {}
        pending = sorted(channel_ids)
        while pending:
            failed: List[Tuple[int, str]] = []
            for channel_id in pending:
                channel, problem = await self._migration_lookup(channel_id)
                if channel is not None:
                    resolved[channel_id] = channel
                elif problem:
                    failed.append((channel_id, problem))
            delay = next(delays, None) if failed else None
            if failed and delay is None:
                for channel_id, problem in failed:
                    logger.error("Migration: channel %s could not be resolved (%s); skipped.", channel_id, problem)
                return resolved, [channel_id for channel_id, _ in failed]
            if failed:
                logger.warning("Migration: %d channel(s) could not be resolved; retrying in %ss.", len(failed), delay)
                await asyncio.sleep(delay)
            pending = [channel_id for channel_id, _ in failed]
        return resolved, []

    async def _migration_lookup(self, channel_id: int) -> Tuple[Optional[Any], str]:
        """(the channel, "") when it resolves; (None, "") when Discord says it is gone (logged); (None, the problem)
        when it could not be resolved now."""
        channel = self.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden):
                logger.warning("Migration: channel %s not found; skipped.", channel_id)
                return None, ""
            except (discord.HTTPException, discord.InvalidData, OSError, asyncio.TimeoutError) as exc:
                return None, f"{type(exc).__name__}: {exc}"
        guild = getattr(channel, "guild", None)
        if guild is None or getattr(guild, "unavailable", False):
            return None, "its server is unavailable"
        return channel, ""

    async def _watched_channels_plan(self, listed: List[Any], delays: Any
                                     ) -> Tuple[Dict[int, Tuple[Dict[int, bool], List[int]]], List[int]]:
        """What WATCHED_CHANNEL_IDS becomes, per server G owning `listed` channels: (each listed channel's current
        on/off, the other channel overrides that are on but were never watched), plus the overrides given up on (left
        as they are). Read before anything is changed: turning G's switch off changes what is_enabled answers."""
        plan: Dict[int, Tuple[Dict[int, bool], List[int]]] = {}
        store = self.auto_translate
        for channel in listed:
            keep, _ = plan.setdefault(channel.guild.id, ({}, []))
            keep[channel.id] = store.is_enabled(channel.guild.id, channel.id, getattr(channel, "parent_id", None))
        enabled_overrides = {guild_id: [channel_id for channel_id, enabled in store.settings(guild_id)[1]
                                        if enabled and channel_id not in keep]
                             for guild_id, (keep, _) in plan.items()}
        resolved, skipped = await self._resolve_for_migration(
            {channel_id for ids in enabled_overrides.values() for channel_id in ids}, delays)
        for guild_id, channel_ids in enabled_overrides.items():
            keep, unwatched_on = plan[guild_id]
            for channel_id in channel_ids:
                # A channel, or a thread of an unwatched one (or gone): never translated before, so off now.
                if channel_id not in skipped and getattr(resolved.get(channel_id), "parent_id", None) not in keep:
                    unwatched_on.append(channel_id)
        return plan, skipped

    def _apply_watched_channels_plan(self, plan: Dict[int, Tuple[Dict[int, bool], List[int]]]) -> None:
        """In each server of the plan the switch goes off, each listed channel keeps its on/off and the overrides
        that were on but never watched go off. A server with no listed channel keeps its state, which from now on
        applies."""
        store = self.auto_translate
        for guild_id, (keep, unwatched_on) in plan.items():
            store.set_guild(guild_id, False)
            for channel_id, enabled in keep.items():
                store.set_channel(guild_id, channel_id, enabled)
            for channel_id in unwatched_on:
                store.set_channel(guild_id, channel_id, False)
            logger.info("Migration: guild %s auto-translates only its watched channel(s) %s.",
                        guild_id, ", ".join(str(cid) for cid, on in keep.items() if on) or "(none)")

    async def on_guild_join(self, guild: discord.Guild):
        """Tell the owner of a server that is not activated yet how to activate it."""
        logger.info("Joined new guild: %s (%s)", guild.name, guild.id)
        if self.auth.is_authorized(guild.id) or guild.owner is None:
            return
        try:
            await guild.owner.send(
                f"Hi! I just joined **{guild.name}**.\n\n"
                "To activate translation, the bot owner must run `/password` in any channel of that server."
            )
        except discord.HTTPException:
            logger.warning("Could not DM owner of guild %s", guild.id)

    async def on_guild_remove(self, guild: discord.Guild):
        """A server that removes the bot loses its activation."""
        self.auth.revoke(guild.id)

    # --- auto-translation triggers ---

    def _auto_translate_applies(self, message: discord.Message) -> bool:
        """A non-empty message by a human (not in IGNORED_USER_IDS), in an activated server with auto-translation on
        in that channel, from an author who is not muted; nothing before the .env migration is done."""
        guild = message.guild
        if guild is None or message.author.bot or message.author.id in IGNORED_USER_IDS or not self._migrated():
            return False
        return (
            bool(message.content.strip())
            and self.auth.is_authorized(guild.id)
            and self.auto_translate.is_enabled(guild.id, message.channel.id, getattr(message.channel, "parent_id", None))
            and not self.mute.is_muted(guild.id, message.author.id)
        )

    async def on_message(self, message: discord.Message):
        """Delete a message that may not be written in a locked post (PostLocks.enforce). Any other one locks the post it
        opens, in a forum that locks new posts, and is queued for auto-translation if it applies and is in a foreign
        language."""
        if await self.post_locks.enforce(message):
            return
        await self.post_locks.lock_new(message)
        language = self._foreign_language(message)
        if language:
            await self._enqueue(PendingMessage(message, language))

    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        """An edit of a message in discord.py's message cache (see _edited)."""
        if before.content != after.content:
            await self._edited(after)

    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        """An edit of a message no longer in discord.py's message cache (a cached one goes to on_message_edit). With no
        earlier version to compare, its text is compared with the text that was translated."""
        if payload.cached_message is None and self._translated.get(payload.message_id) != payload.message.content:
            await self._edited(payload.message)

    async def _edited(self, after: discord.Message) -> None:
        """Re-translate an edited message, but only one that was translated before.

        An edit is on-demand work of its author: inside their cooldown (ON_DEMAND_COOLDOWN) it is held and
        translated when the cooldown ends. A later edit of a held message replaces it, so only the latest text is
        translated.
        """
        if after.id not in self._translated:
            return
        self.cache.invalidate(after.id)
        if after.id in self._held_edits:
            self._held_edits[after.id] = after
            return
        language = await self._edit_language(after)
        if not language:
            return
        wait = self.claim_on_demand(after.author.id, ON_DEMAND_COOLDOWN)
        if wait > 0:
            self._held_edits[after.id] = after
            self._spawn(self._release_held_edit(after.id, after.author.id, wait))
            return
        await self._enqueue(PendingMessage(after, language, updated=True))

    def _foreign_language(self, message: discord.Message) -> Optional[str]:
        """The language code if `message` should be auto-translated (it applies, see _auto_translate_applies, and is in
        a foreign language), else None."""
        if not self._auto_translate_applies(message):
            return None
        return detect_foreign_language(message.content, self.settings_for(message.guild.id))

    async def _edit_language(self, message: discord.Message) -> Optional[str]:
        """_foreign_language for an edited message; None too when its author may not write in the locked post it is in,
        so that an edit can't put new text at the end of that post."""
        language = self._foreign_language(message)
        return None if language is None or await self.post_locks.bars(message) else language

    async def _release_held_edit(self, message_id: int, user_id: int, wait: float) -> None:
        """Translate a held edit's latest text once its author's cooldown ends (dropped if the message was deleted or
        no longer needs translating)."""
        try:
            while True:
                await asyncio.sleep(wait)
                message = self._held_edits.get(message_id)
                if message is None:
                    return
                language = await self._edit_language(message)
                if self._held_edits.get(message_id) is not message:  # edited again or deleted during the check
                    wait = 0
                    continue
                if not language:
                    del self._held_edits[message_id]
                    return
                wait = self.claim_on_demand(user_id, ON_DEMAND_COOLDOWN)
                if wait <= 0:
                    del self._held_edits[message_id]
                    await self._enqueue(PendingMessage(message, language, updated=True))
                    return
        except Exception as exc:
            self._held_edits.pop(message_id, None)
            logger.exception("Held edit of message %s failed: %s", message_id, exc)

    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        self.post_locks.messages_deleted(payload.guild_id, payload.channel_id, {payload.message_id})
        await self._forget_messages({payload.message_id})

    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent):
        self.post_locks.messages_deleted(payload.guild_id, payload.channel_id, set(payload.message_ids))
        await self._forget_messages(set(payload.message_ids))

    async def _forget_messages(self, message_ids: Set[int]) -> None:
        """Drop deleted messages from pending work. Translations already posted stay up (decisions.md W3-1)."""
        for message_id in message_ids:
            self._deleted.remember(message_id)
            self.cache.invalidate(message_id)
            self._held_edits.pop(message_id, None)
        await self._notify_deleted(self._drop_pending(message_ids))

    def _drop_pending(self, message_ids: Set[int]) -> List[PendingMessage]:
        """Remove these messages from the open batches and the queue; returns the removed requests."""
        dropped = [p for batch in self._batches.values() for p in batch.messages if p.message.id in message_ids]
        dropped += [p for p, _ in self._queue if p.message.id in message_ids]
        for batch in self._batches.values():
            batch.messages = [p for p in batch.messages if p.message.id not in message_ids]
        self._queue = [entry for entry in self._queue if entry[0].message.id not in message_ids]
        return dropped

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        """FORCE_TRANSLATE_EMOJI posts the message's translation publicly, every time, also when one is already up
        (decisions.md W5-D11)."""
        settings = self.settings_for(payload.guild_id)
        if not self._is_force_translate_reaction(payload, settings):
            return
        channel = await self._reaction_channel(payload.channel_id)
        if channel is None:
            return

        message_id = payload.message_id
        if message_id in self._reaction_inflight:
            return
        self._reaction_inflight.add(message_id)
        try:
            await self._translate_reacted_message(channel, message_id, payload.member, settings)
        finally:
            self._reaction_inflight.discard(message_id)

    def _is_force_translate_reaction(self, payload: discord.RawReactionActionEvent, settings: GuildSettings) -> bool:
        """The server's FORCE_TRANSLATE_EMOJI, added by a human member of an activated server (once the .env
        migration is done)."""
        emoji = settings.FORCE_TRANSLATE_EMOJI
        if not emoji or payload.guild_id is None or not self._migrated() or _emoji_key(str(payload.emoji)) != _emoji_key(emoji):
            return False
        return not (payload.member is None or payload.member.bot or not self.auth.is_authorized(payload.guild_id))

    async def _reaction_channel(self, channel_id: int) -> Optional[Any]:
        """The channel a reaction was added in, if it can be read; else None."""
        channel = self.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(channel_id)
            except discord.HTTPException:
                return None
        if not isinstance(channel, discord.abc.Messageable):
            return None
        return channel

    async def _translate_reacted_message(self, channel: Any, message_id: int, member: discord.Member,
                                         settings: GuildSettings) -> None:
        """Translate and post one reacted message, or reply to it saying why there is no translation. A "nothing to
        translate" answer is given once per text and config revision. Nothing happens for a message of a bot or of
        IGNORED_USER_IDS, for one already given that answer, or inside the member's on-demand cooldown (a cached
        translation is exempt)."""
        try:
            message = await channel.fetch_message(message_id)
        except discord.Forbidden:
            await self._alert_post_failure(("reaction read", channel.id), f"⚠️ I can't read the reacted message in "
                                           f"<#{channel.id}>: I need the Read Message History permission.",
                                           getattr(getattr(channel, "guild", None), "id", None))
            return
        except discord.HTTPException as exc:
            logger.warning("Could not fetch the reacted message %s: %s", message_id, exc)
            return
        if message.author.bot or message.author.id in IGNORED_USER_IDS:
            return
        if self._reaction_noticed.get(message_id) == (settings.revision, message.content):
            return
        text = message.content
        pending = PendingMessage(message, forced=True, public=True, requested_by=member.display_name, settings=settings)
        if not text.strip():
            if await self._answer_reaction(pending, "Nothing to translate: I found no text in that message "
                                                    "(forwards, images and embeds aren't read)."):
                self._reaction_noticed.remember(message_id, (settings.revision, text))
            return
        # The cooldown is charged only when a model call follows; a cached translation is posted without it.
        cached = self.cache.get(message, settings.TARGET_LANGUAGE, settings.revision) is not None
        if not cached and self.claim_on_demand(member.id, ON_DEMAND_COOLDOWN) > 0:
            return

        owed = [pending]
        try:
            result = await self.translate_message(message, settings.TARGET_LANGUAGE, settings)
            if result.failed:
                logger.warning("Reaction translation failed for message %s", message_id)
            # _deliver posts it or answers why not, and remembers it once that is up.
            await self._post_translations([(pending, TranslationItem(text))], [result], settings, owed)
        except Exception as exc:
            logger.exception("Reaction on message %s failed: %s", message_id, exc)
            await self._fail_all(owed, f"⚠️ A translation asked for by reaction failed: {type(exc).__name__}: {exc}",
                                 message.guild.id)

    async def _answer_reaction(self, pending: PendingMessage, content: str, failure: bool = False) -> bool:
        """Say why a reaction gets no translation, pinging nobody, where its translation would have gone: as a reply to
        the message, or in the dedicated channel with a link to it. A `failure` can be retried, so its answer is
        deleted after REACTION_FAILURE_SECONDS and a message has one at a time. False if nothing was posted: the bot is
        closing, the message is gone, a failure answer is still up, or Discord refused (alerted when forbidden)."""
        message = pending.message
        if self._closing or message.id in self._deleted:
            return False
        if failure:
            now, last = time.monotonic(), self._reaction_failures.get(message.id)
            if last is not None and now - last < REACTION_FAILURE_SECONDS:
                return False
            self._reaction_failures.remember(message.id, now)  # claimed before the await
        options = {"allowed_mentions": discord.AllowedMentions.none(),
                   "delete_after": REACTION_FAILURE_SECONDS if failure else None}
        channel = await self._public_channel(pending)
        options["silent"] = self.post_locks.is_locked(channel)
        try:
            if channel is message.channel:
                await message.reply(content, mention_author=False, **options)
            else:
                await channel.send(f"{message.jump_url} {content}", **options)
            return True
        except discord.Forbidden:
            logger.error("Missing permission to send messages in %s", channel.id)
            await self._alert_post_failure(channel.id, f"⚠️ Missing permission to send messages in <#{channel.id}>.",
                                           message.guild.id)
        except discord.HTTPException as exc:
            logger.error("Failed to answer a reaction on message %s: %s", message.id, exc)
        if failure:
            self._reaction_failures.pop(message.id, None)
        return False

    async def translate_message(self, message: discord.Message, target_language: str,
                                settings: GuildSettings) -> TranslationResult:
        """Forced, cached translation of one message (used by reactions and /translate) into `target_language`, with
        the caller's snapshot of its server's `settings` (personality, context size, cache revision)."""
        guild_id = message.guild.id
        revision = settings.revision
        cached = self.cache.get(message, target_language, revision)
        if cached:
            self.stats.record_cache_hit(guild_id)
            return cached
        text = message.content
        result = await self.api.translate_single(
            await translation_item(message, settings.MAX_CONTEXT_MESSAGES), target_language,
            self.glossary.terms(guild_id), personality=settings.TRANSLATION_NOTE_PERSONALITY,
            max_context=settings.MAX_CONTEXT_MESSAGES, on_sent=lambda: self.stats.record_api_call(guild_id),
        )
        if not (result.failed or result.skipped):
            self.cache.put(message.id, text, target_language, result, revision)
        return result

    # --- batching: per-channel windows feed one shared queue ---

    async def _enqueue(self, pending: PendingMessage) -> None:
        """Add a request to its channel's batch (merging a duplicate) and restart the batch window.

        Each new message restarts the window, so a burst of messages goes in one call; a batch older than
        MAX_BATCH_AGE_SECONDS is flushed at once so a busy channel still gets its translations. Once the bot is
        shutting down, the requesters are told it is restarting instead.
        """
        if self._closing:
            await self._tell_requesters([pending], self._RESTARTING)
            return
        settings = self.settings_for(pending.message.guild.id)
        channel_id = pending.message.channel.id
        batch = self._batches.setdefault(channel_id, TranslationBatch())
        existing = next((p for p in batch.messages if p.message.id == pending.message.id), None)
        if existing is None:
            batch.messages.append(pending)
        else:
            existing.absorb(pending)

        if batch.task and not batch.task.done():
            batch.task.cancel()
        if time.monotonic() - batch.opened_at >= settings.MAX_BATCH_AGE_SECONDS:
            logger.info("Batch in channel %s hit MAX_BATCH_AGE_SECONDS; flushing %d message(s) now.",
                        channel_id, len(batch.messages))
            batch.task = self._spawn(self._flush(channel_id))
        else:
            batch.task = self._spawn(self._flush_after(channel_id, settings.BATCH_WINDOW_SECONDS))

        logger.info("Queued message (lang=%s, forced=%s) from %s in #%s. Batch size: %d",
                    pending.detected_language, pending.forced, pending.message.author.display_name,
                    getattr(pending.message.channel, "name", "unknown"), len(batch.messages))

    async def _flush_after(self, channel_id: int, delay: float) -> None:
        """Flush the channel's batch after `delay` seconds, unless a newer message restarts the window (cancelling this)."""
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:  # the window was restarted by a newer message
            return
        await self._flush(channel_id)

    async def _flush(self, channel_id: int) -> None:
        """Post cached translations now; queue the rest for the dispatcher. If it fails, only the requests it had not
        handed on yet (queued, merged into a queued one, or posted) are told."""
        batch = self._batches.pop(channel_id, None)
        if not batch or not batch.messages:
            return
        prepared: List[PendingMessage] = []
        owed = list(batch.messages)  # the requests this flush still has to answer
        absorbed: List[PendingMessage] = []
        self._preparing.append(prepared)
        self._in_flight.append(owed)
        try:
            # The flush's snapshot (a batch is one channel, so one server) goes with every request it queues.
            settings = self.settings_for(batch.messages[0].message.guild.id)
            cached_entries, cached_results, new_entries = await self._sort_batch(
                batch.messages, settings, prepared, absorbed)
            if self._closing:  # close() has told its requesters
                return
            live = [entry for entry in new_entries if entry[0].message.id not in self._deleted]
            if live:
                self._queue.extend(live)
                self._queue_ready.set()
            prepared.clear()  # queued now (or dropped as deleted)
            owed[:] = [pending for pending, _ in cached_entries]
            await self._notify_deleted([pending for pending, _ in new_entries if pending.message.id in self._deleted])
            if cached_entries and not self._closing:
                await self._post_translations(cached_entries, cached_results, settings, owed)
        except Exception as exc:
            logger.exception("Flush failed for channel %s: %s", channel_id, exc)
            # A queued request this flush took out to rebuild (see _sort_batch) is lost too: its requesters are told.
            # A request merged into a queued one is answered with it.
            taken = [p for p in prepared if not any(p is m for m in owed)]
            failed = [p for p in owed + taken if not any(p is a for a in absorbed)]
            await self._fail_all(failed,
                                 f"⚠️ Translation batch failed in <#{channel_id}>: {type(exc).__name__}: {exc}",
                                 batch.messages[0].message.guild.id)
        finally:
            self._preparing = [group for group in self._preparing if group is not prepared]
            self._in_flight = [group for group in self._in_flight if group is not owed]

    async def _sort_batch(
        self, pendings: List[PendingMessage], settings: GuildSettings, prepared: Optional[List[PendingMessage]] = None,
        absorbed: Optional[List[PendingMessage]] = None,
    ) -> Tuple[List[QueuedItem], List[TranslationResult], List[QueuedItem]]:
        """Sort a batch of one server, oldest message first, into cached translations (entries and their results) and
        new entries (with context) still to translate. A message already queued absorbs its duplicate unless that
        was edited; an edit replaces it, so only the latest text is translated. Each new entry carries `settings`, the
        flush's snapshot, to its call and post. Each new entry's request is added to `prepared` before its context is
        awaited (the caller clears it once they are queued); each request merged into a queued one is added to
        `absorbed` (the queued one answers its requesters)."""
        prepared = [] if prepared is None else prepared
        absorbed = [] if absorbed is None else absorbed
        revision = settings.revision
        cached_entries: List[QueuedItem] = []
        cached_results = []
        new_entries: List[QueuedItem] = []
        for pending in sorted(pendings, key=lambda p: p.message.created_at):
            cached = self.cache.get(pending.message, settings.TARGET_LANGUAGE, revision)
            if cached:
                self.stats.record_cache_hit(pending.message.guild.id)
                cached_entries.append((pending, TranslationItem(pending.message.content)))
                cached_results.append(cached)
                continue
            queued = next((p for p, _ in self._queue if p.message.id == pending.message.id), None)
            if queued:
                queued.absorb(pending)
                absorbed.append(pending)
                if not pending.updated:
                    continue
                # A newer edit: the queued entry (now holding the latest message) is rebuilt with the latest text.
                self._queue = [entry for entry in self._queue if entry[0] is not queued]
                pending = queued
            prepared.append(pending)
            item = await translation_item(pending.message, settings.MAX_CONTEXT_MESSAGES, count_gaps=True)
            pending.settings = settings
            new_entries.append((pending, item))
        return cached_entries, cached_results, new_entries

    async def _dispatch_loop(self) -> None:
        """Whenever a key frees up, send everything queued so far (per guild, within budget) as one call. Stops once
        the bot is closing."""
        while not self._closing:
            await self._queue_ready.wait()
            if self._closing:
                return
            if not self._queue:
                self._queue_ready.clear()
                continue
            key = None
            try:
                key = await self.api.acquire()
                if self._closing:
                    pass  # close() has told everyone queued; the key is released below
                elif key is None:
                    dropped, self._queue = self._queue, []
                    logger.error("No API key available; dropping %d queued message(s).", len(dropped))
                    await self._post_translations(dropped, [TranslationResult("", failed=True) for _ in dropped])
                elif self._queue:
                    self._spawn(self._translate_queued(key, self._take_packed()))
                    key = None  # the task owns the claimed key now
            except Exception as exc:
                logger.exception("Dispatcher error: %s", exc)
            if key is not None:
                await self.api.release(key, used=False)
            if not self._queue:
                self._queue_ready.clear()

    def _queued_settings(self, pending: PendingMessage) -> GuildSettings:
        """The snapshot a queued request carries; one taken now for a request queued without one (only tests and
        callers outside the flush build those)."""
        return pending.settings or self.settings_for(pending.message.guild.id)

    def _take_packed(self) -> List[QueuedItem]:
        """Take queued items from the first item's guild (one glossary per call) and with the same setting values
        (one prompt per call) while they fit the budget, each counted with its own full context and quote. The first
        item of that group that doesn't fit ends the taking, so its later items wait with it and keep their order;
        the first is always taken, alone if it is over the budget by itself (sent whole, decisions.md P6)."""
        first = self._queue[0][0]
        guild_id = first.message.guild.id
        settings = self._queued_settings(first)
        budget = batch_budget(settings.TARGET_LANGUAGE, self.glossary.terms(guild_id),
                              settings.TRANSLATION_NOTE_PERSONALITY, settings.MAX_CONTEXT_MESSAGES)
        taken: List[QueuedItem] = []
        rest: List[QueuedItem] = []
        used = 0
        full = False  # an item of the group did not fit: the group's later items wait too
        for entry in self._queue:
            same = entry[0].message.guild.id == guild_id and self._queued_settings(entry[0]).same_values(settings)
            if same and not full and (not taken or used + entry[1].size <= budget):
                taken.append(entry)
                used += entry[1].size
            else:
                full = full or same
                rest.append(entry)
        self._queue = rest
        return taken

    async def _translate_queued(self, key: ApiKey, entries: List[QueuedItem]) -> None:
        """Translate `entries` on the claimed `key`. If no request ever went out on it, it's released here."""
        calls_before = key.calls
        pendings = [pending for pending, _ in entries]
        owed = list(pendings)  # the requests not delivered yet: a failure tells only these
        self._in_flight.append(owed)
        try:
            guild_id = pendings[0].message.guild.id  # a pack is one server with one set of values (_take_packed)
            settings = self._queued_settings(pendings[0])
            logger.info("Sending %d message(s) to %s", len(entries), key.name)
            results = await self.api.translate_batch(
                [replace(item, requested=pending.asked) for pending, item in entries],
                settings.TARGET_LANGUAGE, self.glossary.terms(guild_id), key=key,
                personality=settings.TRANSLATION_NOTE_PERSONALITY, max_context=settings.MAX_CONTEXT_MESSAGES,
                on_sent=lambda: self.stats.record_api_call(guild_id),
            )
            for (pending, item), result in zip(entries, results):
                if not (result.failed or result.skipped):
                    self.cache.put(pending.message.id, item.text, settings.TARGET_LANGUAGE, result,
                                   self._queued_settings(pending).revision)
            await self._post_translations(entries, results, settings, owed)
        except Exception as exc:
            logger.exception("Translation call failed: %s", exc)
            await self._fail_all(owed, f"⚠️ A translation call failed: {type(exc).__name__}: {exc}",
                                 pendings[0].message.guild.id if pendings else None)
        finally:
            self._in_flight = [group for group in self._in_flight if group is not owed]
            if key.calls == calls_before:
                await self.api.release(key, used=False)

    async def _notify_deleted(self, pendings: Sequence[PendingMessage]) -> None:
        """Tell the requesters of these requests that their message was deleted before it was translated."""
        await self._tell_requesters(pendings, "That message was deleted before it could be translated.")

    async def _fail_all(self, pendings: List[PendingMessage], log_text: str, guild_id: Optional[int] = None) -> None:
        """Alert the log channel (of `guild_id`, the server the work belongs to) and tell the requesters it failed."""
        await self.notify_log_channel(log_text, guild_id)
        await self._tell_requesters(
            pendings, "❌ Something went wrong while translating that. Please try again in a moment.", failure=True)

    async def _tell_requesters(self, pendings: Sequence[PendingMessage], content: str, failure: bool = False) -> bool:
        """Tell everyone who asked for these translations `content` (auto-translations have nobody): privately, or in
        public for a reaction (_answer_reaction, also for `failure`). True if a reaction was answered."""
        answered = False
        for pending in pendings:
            for interaction in pending.interactions:
                await _followup(interaction, content=content)
            if pending.requested_by:
                answered = await self._answer_reaction(pending, content, failure) or answered
        return answered

    # --- posting ---

    async def _post_translations(self, entries: Sequence[QueuedItem], results: List[TranslationResult],
                                 settings: Optional[GuildSettings] = None,
                                 owed: Optional[List[PendingMessage]] = None) -> None:
        """Deliver each result; an entry's item holds the exact text that was translated. Each request delivered (or
        handed on) is taken out of `owed`, the caller's list of requests it still has to answer.

        `settings` is the snapshot of the entries' one server; without it (entries of several servers) each entry
        uses the snapshot it was queued with. Every server's dedicated channel in use is resolved before anything is
        delivered.
        """
        entry_settings = [settings or self._queued_settings(pending) for pending, _ in entries]
        dedicated_by_server: Dict[Tuple[int, Any], Optional[Any]] = {}
        for (pending, _), entry in zip(entries, entry_settings):
            key = (pending.message.guild.id, entry.TRANSLATIONS_CHANNEL_ID)
            if entry.OUTPUT_MODE == "dedicated_channel" and key not in dedicated_by_server:
                dedicated_by_server[key] = await self._dedicated_channel(*key)
        for (pending, item), result, entry in zip(entries, results, entry_settings):
            dedicated = dedicated_by_server.get((pending.message.guild.id, entry.TRANSLATIONS_CHANNEL_ID))
            channel = self._output_channel(pending, dedicated, entry, self._excluded_from_dedicated(pending))
            await self._deliver(channel, pending, result, item.text, entry)
            if owed is not None:
                owed[:] = [p for p in owed if p is not pending]

    def _excluded_from_dedicated(self, pending: PendingMessage) -> bool:
        """True when a mod excluded the message's channel (or a thread's parent channel) from the translations channel.

        A private thread always counts as excluded (decisions.md), whatever the store says. So does a channel of
        unknown kind (a message in an uncached channel arrives as a PartialMessageable with no type) and a thread
        whose parent is unknown: their translations stay where they are rather than risk copying a private thread
        into the shared channel.
        """
        channel = pending.message.channel
        channel_type = getattr(channel, "type", None)
        parent_id = getattr(channel, "parent_id", None)
        if channel_type is None or channel_type == discord.ChannelType.private_thread:
            return True
        if parent_id is None and channel_type in _THREAD_TYPES:
            return True
        return self.auto_translate.is_excluded(pending.message.guild.id, channel.id, parent_id)

    async def _dedicated_channel(self, guild_id: int, channel_id: Optional[int]) -> Optional[Any]:
        """Server `guild_id`'s translations channel `channel_id`, or None if it is missing, unreachable or not a
        channel of that server (logged, and alerted to that server's log channel)."""
        dedicated = self.get_channel(channel_id) if channel_id else None
        if (not isinstance(dedicated, discord.abc.Messageable)
                or getattr(getattr(dedicated, "guild", None), "id", None) != guild_id):
            logger.error("Dedicated translations channel %s of guild %s not found", channel_id, guild_id)
            await self._alert_post_failure(
                ("translations channel", guild_id),
                "⚠️ The translations channel is missing or unreachable: translations post in their own channels "
                "until it's fixed.", guild_id)
            return None
        return dedicated

    async def _public_channel(self, pending: PendingMessage) -> Any:
        """Where a public answer to this one request goes: the same channel as its translation (_output_channel)."""
        settings = self._queued_settings(pending)
        excluded = self._excluded_from_dedicated(pending)
        dedicated = None
        if settings.OUTPUT_MODE == "dedicated_channel" and not excluded:
            dedicated = await self._dedicated_channel(pending.message.guild.id, settings.TRANSLATIONS_CHANNEL_ID)
        return self._output_channel(pending, dedicated, settings, excluded)

    @staticmethod
    def _output_channel(pending: PendingMessage, dedicated: Optional[Any], settings: GuildSettings,
                        excluded: bool = False) -> Any:
        """Where a public translation goes: the source channel or, in dedicated mode (the server's `settings`), the
        server's `dedicated` channel. A channel excluded by a mod (`excluded`) keeps posting in itself, and so does
        every channel while the dedicated one is unusable (`dedicated` None)."""
        if settings.OUTPUT_MODE == "dedicated_channel" and not excluded and dedicated is not None:
            return dedicated
        return pending.message.channel

    async def _deliver(self, channel: Any, pending: PendingMessage, result: TranslationResult, text: str,
                       settings: GuildSettings) -> None:
        """Post `result`, the translation of `text`, with its server's `settings`. If the message was edited since,
        re-queue it once instead (see _requeue_edited); if a request with newer text is already waiting, leave the
        posting to that one."""
        message_id = pending.message.id
        if self._closing:  # nothing is posted once close() started (it tells the requesters it knows of)
            return
        if message_id in self._deleted:
            await self._notify_deleted([pending])
            return
        newer = self._waiting_request(pending)
        if newer is not None and newer.message.content != text:
            # A later edit is already waiting: this result is stale, its requesters get the newer one instead.
            newer.interactions.extend(pending.interactions)
            newer.forced = newer.forced and pending.forced
            newer.public = newer.public or pending.public
            newer.requested_by = newer.requested_by or pending.requested_by
            newer.updated = newer.updated or pending.updated
            return
        if pending.message.content != text and not pending.updated:
            await self._requeue_edited(pending)
            return
        if result.failed:
            logger.warning("Translation failed for message %s; not posting it.", pending.message.id)
            await self._tell_requesters(
                [pending], "❌ Couldn't translate that right now. Please try again in a moment.", failure=True)
            return
        if result.skipped:
            if not pending.forced:  # detection sent it, for nothing
                self.stats.record_not_needed(pending.message.guild.id)
            if await self._tell_requesters([pending], _nothing_to_translate(settings.TARGET_LANGUAGE)):
                self._reaction_noticed.remember(message_id, (settings.revision, text))
            return

        embed = self._embed_for(pending, result, text, settings)
        posted = pending.posts_publicly and channel is not None and await self._send_public(channel, embed) is not None
        if posted:  # edits are followed only for a translation everyone saw (decisions.md W5-D11)
            self._translated.remember(message_id, text)
        delivered = posted
        for interaction in pending.interactions:
            delivered = await _followup(interaction, embed=embed) or delivered
        if delivered:
            self.stats.record_translation(pending.message.guild.id, result.source_language)

    async def _requeue_edited(self, pending: PendingMessage) -> None:
        """Queue a request again for its message's edited text, with the checks an edit event makes: an
        auto-translation whose message no longer needs translating (now in the target language, author muted, ...) is
        dropped; whoever asked for it still gets theirs, in public only for a reaction."""
        pending.updated = True
        if not pending.forced:
            language = await self._edit_language(pending.message)
            if language:
                pending.detected_language = language
            elif pending.asked:
                pending.forced, pending.public = True, bool(pending.requested_by)
            else:
                return
        await self._enqueue(pending)

    def _waiting_request(self, pending: PendingMessage) -> Optional[PendingMessage]:
        """Another request for the same message still waiting to be translated (in its channel's open batch, in a
        flush preparing it, or in the queue), or None."""
        message_id = pending.message.id
        batch = self._batches.get(pending.message.channel.id)
        waiting = list(batch.messages) if batch else []
        waiting += [p for group in self._preparing for p in group]
        waiting += [p for p, _ in self._queue]
        return next((p for p in waiting if p.message.id == message_id and p is not pending), None)

    @staticmethod
    def _embed_for(pending: PendingMessage, result: TranslationResult, text: str, settings: GuildSettings) -> discord.Embed:
        """The translation embed, badged ✏️ for edited messages and 🔦 for forced ones."""
        badge = ("✏️ " if pending.updated else "") + ("🔦 " if pending.forced else "")
        if pending.updated:
            footer = "This message was edited after being translated."
        elif pending.requested_by:
            footer = f"Requested by {pending.requested_by} via {settings.FORCE_TRANSLATE_EMOJI} reaction"
        else:
            footer = ""
        return translation_embed(result, text, settings.TARGET_LANGUAGE, pending.message, badge, footer)

    async def _send_public(self, channel: Any, embed: discord.Embed) -> Optional[discord.Message]:
        """Send the embed, silently in a locked post; on failure log it (a missing permission is also alerted, see
        _alert_post_failure) and return None."""
        channel_id = getattr(channel, "id", "unknown")
        try:
            return await channel.send(embed=embed, silent=self.post_locks.is_locked(channel))
        except discord.Forbidden:
            logger.error("Missing permission to send messages in %s", channel_id)
            await self._alert_post_failure(channel_id, f"⚠️ Missing permission to send messages in <#{channel_id}>.",
                                           getattr(getattr(channel, "guild", None), "id", None))
        except discord.HTTPException as exc:
            logger.error("Failed to send translation in %s: %s", channel_id, exc)
        return None

    async def _alert_post_failure(self, channel_id: Any, text: str, guild_id: Optional[int] = None) -> None:
        """Alert the log channel of `guild_id` (the server it happened in) about a channel translations can't be posted
        to, at most once per `channel_id` (a channel, a server's missing translations channel, or a locked post) per
        POST_FAILURE_ALERT_INTERVAL: a busy channel would otherwise raise one alert per message. An alert no log
        channel took is in the console log (notify_log_channel), so it uses up the window too."""
        now = time.monotonic()
        last = self._post_failure_alerts.get(channel_id)
        if last is not None and now - last < POST_FAILURE_ALERT_INTERVAL:
            return
        self._post_failure_alerts[channel_id] = now  # claimed before the await, so concurrent failures alert once
        await self.notify_log_channel(text, guild_id)
