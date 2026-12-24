"""Locked forum posts (/postlock): deleting what others say there, the notice in the post and its button.

Discord sends an ephemeral message only as the answer to a command or a button, so a deleted message can't be
answered privately by itself. Each locked post therefore holds one notice with a button: whoever presses it privately
gets back the text of their own messages deleted there in the last HELD_MESSAGE_SECONDS.
"""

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
        """Hold one deleted message (and let go of every expired one)."""
        self._drop_expired()
        held = self._held.setdefault((post_id, user_id), [])
        held.append(HeldMessage(text, had_files, time.monotonic()))
        del held[:-HELD_MESSAGES_PER_USER]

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
    return (f"🔒 **This post is locked.** Only <@{owner_id}> and the people they picked can write here; "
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
        self._posting: Set[int] = set()  # posts whose notice is being posted right now

    def notice_view(self) -> NoticeView:
        """The button for a notice, or to register at startup for the notices already posted."""
        return NoticeView(self.held)

    @staticmethod
    def may_talk(member: Any, post: discord.Thread, lock: PostLock) -> bool:
        """The post's creator, the people and roles they picked, and whoever could write in a thread Discord itself
        locked (Manage Threads)."""
        if member.id == post.owner_id or member.id in lock.users:
            return True
        if not isinstance(member, discord.Member):
            return False
        return any(role.id in lock.roles for role in member.roles) or post.permissions_for(member).manage_threads

    async def enforce(self, message: discord.Message) -> bool:
        """Delete a message its author may not write in a locked post, and hold its text for them. True if it is gone.
        False leaves it alone: the post isn't locked, the author may talk (bots, webhooks and Discord's own system
        messages always may), or Discord refused the deletion (alerted when a permission is missing)."""
        guild, post = message.guild, message.channel
        lock = self.store.lock_of(guild.id, post.id) if guild is not None else None
        # A post or forum discord.py doesn't know can't tell who its creator or moderators are: delete nothing.
        if lock is None or not isinstance(post, discord.Thread) or post.parent is None or self._is_notice(message):
            return False
        if (message.author.bot or message.webhook_id or message.is_system()
                or self.may_talk(message.author, post, lock)):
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
        if self._buried(post.id, lock):
            await self._post_notice(post)
        return True

    @staticmethod
    def _is_notice(message: discord.Message) -> bool:
        """True for the bot's own notice, the only message of its own with that button."""
        return message.author.id == message.guild.me.id and any(
            getattr(item, "custom_id", None) == SHOW_BUTTON_ID
            for row in message.components for item in getattr(row, "children", ()))

    def _buried(self, post_id: int, lock: PostLock) -> bool:
        """True when the notice is missing, or something was written below it (or that isn't known)."""
        last = self._last_talk.get(post_id)
        return lock.notice is None or last is None or last > lock.notice

    async def lock(self, post: discord.Thread) -> bool:
        """Lock a post of an allowed forum and post its notice. False if the notice could not be posted (the post is
        locked all the same, and the next deleted message tries again)."""
        if not self.store.lock(post.guild.id, post.parent_id, post.id):
            return True
        return await self._post_notice(post)

    async def unlock(self, post: discord.Thread) -> None:
        """Unlock a post and delete its notice."""
        notice = self.store.unlock(post.guild.id, post.id)
        self._last_talk.pop(post.id, None)
        if notice is not None:
            await self.delete_notice(post, notice)

    async def _post_notice(self, post: discord.Thread) -> bool:
        """Post the notice as the post's newest message and delete the previous one. False if Discord refused it."""
        if post.id in self._posting:
            return True
        self._posting.add(post.id)
        view = self.notice_view()
        try:
            notice = await post.send(_notice_text(post.owner_id), view=view, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            logger.warning("Could not post the notice in the locked post %s: %s", post.id, exc)
            return False
        finally:
            self._posting.discard(post.id)
            view.stop()  # the view registered at startup answers every notice; discord.py would keep this one for ever
        lock = self.store.lock_of(post.guild.id, post.id)
        previous = lock.notice if lock is not None else None
        if not self.store.set_notice(post.guild.id, post.id, notice.id):
            previous = notice.id  # unlocked while the notice was on its way
        else:
            self._last_talk.remember(post.id, self._last_talk.get(post.id) or 0)
        if previous is not None:
            await self.delete_notice(post, previous)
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
        """Forget a notice someone deleted; the next deleted message posts a new one."""
        lock = self.store.lock_of(guild_id, channel_id) if guild_id is not None else None
        if lock is not None and lock.notice in message_ids:
            self.store.set_notice(guild_id, channel_id, None)
