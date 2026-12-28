"""Locked forum posts (/postlock): deleting what others say there, the notice in the post and its button.

Discord sends an ephemeral message only as the answer to a command or a button, so a deleted message can't be
answered privately by itself. Each locked post therefore holds one notice with a button: whoever presses it privately
gets back the text of their own messages deleted there in the last HELD_MESSAGE_SECONDS. A notice that someone
deleted stays away until the post is locked again.

Following a post notifies people of every message in it, so whatever the bot itself writes in a locked post is sent
silently: only the people who may write there reach its followers.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, Tuple

import discord

from translatebot.bot.embeds import _followup
from translatebot.cache import BoundedDict
from translatebot.config import HELD_MESSAGE_SECONDS, HELD_MESSAGES_PER_USER, MAX_TRACKED_MESSAGES, logger
from translatebot.stores.guild import PostLock, PostLockStore

# The button's fixed id: notices posted before a restart keep working, and the bot recognises its own notice by it.
SHOW_BUTTON_ID = "postlock:show"
_MESSAGE_LIMIT = 2000  # characters in one bot message; a member with Nitro can write twice that
_HELD_MINUTES = int(HELD_MESSAGE_SECONDS // 60)
EXPIRY_MARGIN = 0.5  # seconds after a held text expires that it is dropped (a timer may fire a moment early)


@dataclass(frozen=True)
class HeldMessage:
    """One deleted message: its text, whether it had files or stickers, and time.monotonic() when it was deleted."""
    text: str
    had_files: bool
    deleted_at: float


class HeldMessages:
    """In memory only: the newest HELD_MESSAGES_PER_USER deleted messages per (post, author), each for
    HELD_MESSAGE_SECONDS."""

    def __init__(self):
        self._held: Dict[Tuple[int, int], List[HeldMessage]] = {}

    def add(self, post_id: int, user_id: int, text: str, had_files: bool) -> None:
        """Hold one deleted message, and drop it from memory when its time is up."""
        held = self._held.setdefault((post_id, user_id), [])
        held.append(HeldMessage(text, had_files, time.monotonic()))
        del held[:-HELD_MESSAGES_PER_USER]
        asyncio.get_running_loop().call_later(HELD_MESSAGE_SECONDS + EXPIRY_MARGIN, self._drop_expired)

    def get(self, post_id: int, user_id: int) -> List[HeldMessage]:
        """The author's messages still held for this post, oldest first."""
        self._drop_expired()
        return list(self._held.get((post_id, user_id), ()))

    def _drop_expired(self) -> None:
        oldest = time.monotonic() - HELD_MESSAGE_SECONDS
        for key, held in list(self._held.items()):
            kept = [message for message in held if message.deleted_at > oldest]
            if kept:
                self._held[key] = kept
            else:
                del self._held[key]


class AnsweringView(discord.ui.View):
    """A view whose failed buttons and menus answer the user, like failed commands do (commands/admin.py)."""

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        logger.error("%s: %s failed", type(self).__name__, getattr(item, "custom_id", item), exc_info=error)
        text = "❌ Something went wrong with that. Please try again in a moment."
        if interaction.response.is_done():
            await _followup(interaction, content=text)
            return
        try:
            await interaction.response.send_message(text, ephemeral=True)
        except discord.HTTPException as exc:
            logger.error("Failed to report a button error: %s", exc)


class NoticeView(AnsweringView):
    """The button under every notice. It never times out: the bot registers one at startup (setup_hook)."""

    def __init__(self, held: HeldMessages):
        super().__init__(timeout=None)
        self._held = held

    @discord.ui.button(label="Show my deleted message", emoji="📋", style=discord.ButtonStyle.secondary,
                       custom_id=SHOW_BUTTON_ID)
    async def show(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        """Privately send the presser their own held messages. Each text is a message of its own, as typed, so that
        copying the message copies exactly the text."""
        held = self._held.get(interaction.channel_id, interaction.user.id)
        texts = [message.text for message in held if message.text]
        if not held:
            text = f"ℹ️ I have no message of yours from this post. I only keep them for {_HELD_MINUTES} minutes."
        elif texts:
            text = "🔒 This post is locked, so please don't write here. This is what you wrote, for you to copy:"
        else:
            text = "🔒 This post is locked, so please don't write here."
        if any(message.had_files for message in held):
            text += "\n-# Files and stickers can't be brought back."
        await interaction.response.send_message(text, ephemeral=True)
        for original in texts:
            for start in range(0, len(original), _MESSAGE_LIMIT):
                await _followup(interaction, content=original[start:start + _MESSAGE_LIMIT],
                                allowed_mentions=discord.AllowedMentions.none(), suppress_embeds=True)


def _notice_text(owner_id: Optional[int]) -> str:
    """The notice in a locked post."""
    return (f"🔒 **This post is locked.** Only <@{owner_id}>, the people they picked and server admins can write here; "
            "other messages are deleted.\n"
            f"-# Did yours just vanish? Press the button within {_HELD_MINUTES} minutes to get its text back.")


class PostLocks:
    """Keeps locked posts quiet. `alert(key, text, guild_id)` tells a server's log channel about a problem, at most
    once per key in a while (TranslateBot._alert_post_failure)."""

    def __init__(self, store: PostLockStore, alert: Callable[[Any, str, int], Awaitable[None]]):
        self.store = store
        self.held = HeldMessages()
        self._alert = alert
        # post id -> id of the last message that stayed in it, to tell whether the notice is still the last one.
        # Unknown after a restart: then the notice counts as buried and moves down once.
        self._last_talk = BoundedDict(MAX_TRACKED_MESSAGES)
        self._moving: Set[int] = set()  # posts whose notice is being moved right now

    def notice_view(self) -> NoticeView:
        """The button for a notice, or to register at startup for the notices already posted."""
        return NoticeView(self.held)

    @staticmethod
    def may_talk(member: Any, post: discord.Thread, lock: PostLock) -> bool:
        """The post's creator, the people and roles they picked, and the server's owner and administrators. Moderation
        permissions such as Manage Threads don't count (guild_permissions of the owner include Administrator)."""
        if member.id == post.owner_id or member.id in lock.users:
            return True
        if not isinstance(member, discord.Member):
            return False
        return member.guild_permissions.administrator or any(role.id in lock.roles for role in member.roles)

    def is_locked(self, channel: Any) -> bool:
        """True for a post that is locked now."""
        guild = getattr(channel, "guild", None)
        return guild is not None and self.store.lock_of(guild.id, channel.id) is not None

    async def lock_new(self, message: discord.Message) -> None:
        """Lock a new post of a forum that locks its posts automatically. It is done at the post's first message (the
        one with the post's own id), not when the post is created: Discord takes no notice before that message."""
        guild = message.guild
        if guild is None or message.id != message.channel.id or not self.store.auto_forums(guild.id):
            return
        post = await self._post_of(message)
        if post is not None and post.parent_id in self.store.auto_forums(guild.id):
            await self.lock(post)

    async def enforce(self, message: discord.Message) -> bool:
        """Delete a message its author may not write in a locked post, and hold its text for them. True if it is gone.
        False leaves it alone: the post isn't locked, the author may talk (bots, webhooks and Discord's own system
        messages always may), or Discord refused the deletion (alerted when a permission is missing)."""
        guild = message.guild
        lock = self.store.lock_of(guild.id, message.channel.id) if guild is not None else None
        if lock is None or self._is_notice(message):
            return False
        if self._always_stays(message):
            self._last_talk.remember(message.channel.id, message.id)
            return False
        post = await self._post_of(message)
        if post is None:
            return False
        if self.may_talk(message.author, post, lock):
            self._last_talk.remember(post.id, message.id)
            return False
        try:
            await message.delete()
        except discord.NotFound:
            pass  # someone was faster; the text is still held for its author
        except discord.HTTPException as exc:
            logger.warning("Could not delete message %s in the locked post %s: %s", message.id, post.id, exc)
            if isinstance(exc, discord.Forbidden):
                await self._alert(("post lock", post.id), f"⚠️ <#{post.id}> is locked, but I can't delete messages there: "
                                  "I need the Manage Messages permission.", guild.id)
            self._last_talk.remember(post.id, message.id)
            return False
        self.held.add(post.id, message.author.id, message.content, bool(message.attachments or message.stickers))
        lock = self.store.lock_of(guild.id, post.id)  # again: the post may have been unlocked during the deletion
        if lock is not None and lock.notice is not None and self._buried(post.id, lock.notice):
            await self._move_notice(post, lock.notice)
        return True

    async def bars(self, message: discord.Message) -> bool:
        """True if `message` is in a locked post and its author may not write there now. Such a message can only be from
        before the lock: it stays, edited or not, but an edit of it is not posted again as a new translation."""
        guild = message.guild
        lock = self.store.lock_of(guild.id, message.channel.id) if guild is not None else None
        if lock is None or self._always_stays(message):
            return False
        post = await self._post_of(message)
        return post is not None and not self.may_talk(message.author, post, lock)

    @staticmethod
    def _always_stays(message: discord.Message) -> bool:
        """Bots, webhooks and Discord's own system messages may always write in a locked post."""
        return bool(message.author.bot or message.webhook_id or message.is_system())

    @staticmethod
    async def _post_of(message: discord.Message) -> Optional[discord.Thread]:
        """The forum post a message was written in. discord.py forgets a post while it is archived, so the message
        that reopens one can arrive before the post is known again: it is fetched then. None (logged) if Discord doesn't
        give it or its forum is unknown: nobody can tell who its creator and moderators are, so nothing is deleted."""
        post = message.channel
        if not isinstance(post, discord.Thread):
            try:
                post = await message.guild.fetch_channel(post.id)
            except (discord.HTTPException, discord.InvalidData) as exc:
                logger.warning("Could not look up the forum post %s: %s", post.id, exc)
                return None
        if not isinstance(post, discord.Thread) or post.parent is None:
            logger.warning("The forum of the post %s is unknown; its messages are left alone.", post.id)
            return None
        return post

    @staticmethod
    def _is_notice(message: discord.Message) -> bool:
        """True for the bot's own notice, the only message of its own with that button."""
        return message.author.id == message.guild.me.id and any(
            getattr(item, "custom_id", None) == SHOW_BUTTON_ID
            for row in message.components for item in getattr(row, "children", ()))

    def _buried(self, post_id: int, notice_id: int) -> bool:
        """True when something was written below the notice, or that isn't known."""
        last = self._last_talk.get(post_id)
        return last is None or last > notice_id

    async def lock(self, post: discord.Thread) -> bool:
        """Lock a post of an allowed forum and post its notice. False if the notice could not be posted (the post is
        locked all the same; unlocking and locking it again retries)."""
        if not self.store.lock(post.guild.id, post.parent_id, post.id):
            return True
        return await self._post_notice(post, replaces=None)

    async def unlock(self, post: discord.Thread) -> None:
        """Unlock a post and delete its notice."""
        notice = self.store.unlock(post.guild.id, post.id)
        self._last_talk.pop(post.id, None)
        if notice is not None:
            await self.delete_notice(post, notice)

    async def _move_notice(self, post: discord.Thread, notice_id: int) -> None:
        """Replace the notice by a new one at the end of the post, unless someone deleted it (even while the bot was
        off): then it stays away. A new one that can't be posted leaves the old one where it is."""
        if post.id in self._moving:
            return
        self._moving.add(post.id)
        try:
            if await self._is_there(post, notice_id):
                await self._post_notice(post, replaces=notice_id)
            else:
                self.store.set_notice(post.guild.id, post.id, None, replaces=notice_id)
        finally:
            self._moving.discard(post.id)

    @staticmethod
    async def _is_there(post: discord.Thread, message_id: int) -> bool:
        """False only when Discord says the message is gone."""
        try:
            await post.fetch_message(message_id)
        except discord.NotFound:
            return False
        except discord.HTTPException as exc:
            logger.warning("Could not look up the notice %s in post %s: %s", message_id, post.id, exc)
        return True

    async def _post_notice(self, post: discord.Thread, replaces: Optional[int]) -> bool:
        """Post a notice and delete the one it `replaces` (None: the post has none). If the post was unlocked or its
        notice changed or deleted meanwhile, the new one goes instead. False if Discord refused the new one."""
        view = self.notice_view()
        try:
            notice = await post.send(_notice_text(post.owner_id), view=view, silent=True,
                                     allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            logger.warning("Could not post the notice in the locked post %s: %s", post.id, exc)
            if isinstance(exc, discord.Forbidden):
                await self._alert(("post lock notice", post.id), f"⚠️ <#{post.id}> is locked, but I can't post the notice "
                                  "that gives people their deleted text back: I need the Send Messages in Posts permission.",
                                  post.guild.id)
            return False
        finally:
            view.stop()  # the view registered at startup answers every notice; discord.py would keep this one for ever
        if not self.store.set_notice(post.guild.id, post.id, notice.id, replaces=replaces):
            await self.delete_notice(post, notice.id)
            return True
        self._last_talk.remember(post.id, self._last_talk.get(post.id) or 0)
        if replaces is not None:
            await self.delete_notice(post, replaces)
        return True

    @staticmethod
    async def delete_notice(post: Any, notice_id: int) -> None:
        """Delete a notice in `post` (any channel object with get_partial_message); one that is gone is fine."""
        try:
            await post.get_partial_message(notice_id).delete()
        except discord.NotFound:
            pass
        except discord.HTTPException as exc:
            logger.warning("Could not delete the notice %s in post %s: %s", notice_id, post.id, exc)

    def messages_deleted(self, guild_id: Optional[int], channel_id: int, message_ids: Set[int]) -> None:
        """Forget a notice someone deleted, so that it isn't posted again until the post is locked anew."""
        lock = self.store.lock_of(guild_id, channel_id) if guild_id is not None else None
        if lock is not None and lock.notice in message_ids:
            self.store.set_notice(guild_id, channel_id, None, replaces=lock.notice)
