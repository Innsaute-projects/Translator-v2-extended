"""The /postlock command: a private panel to lock a forum post, pick who may still talk in it and, for server admins,
choose the forums where posts can be locked."""

from typing import List, Optional, Tuple

import discord

from translatebot.bot.core import TranslateBot
from translatebot.bot.embeds import _followup
from translatebot.bot.post_lock import AnsweringView
from translatebot.commands.helpers import _guild_id, _require_activated, _save_note, is_admin
from translatebot.config import PANEL_TIMEOUT_SECONDS, POST_LOCK_PICKS, logger
from translatebot.stores.guild import PostLock


def register(bot: TranslateBot) -> None:
    """Add /postlock to bot.tree."""
    @bot.tree.command(name="postlock", description="Lock your forum post, so only you and people you pick can write in it.")
    async def postlock_command(interaction: discord.Interaction):
        if not await _require_activated(interaction, bot):
            return
        _, refusal = _own_post(bot, interaction)
        if refusal and not is_admin(interaction):
            await interaction.response.send_message(refusal, ephemeral=True)
            return
        panel = PostLockPanel(bot, interaction)
        await interaction.response.send_message(
            panel.text, view=panel, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def _own_post(bot: TranslateBot, interaction: discord.Interaction) -> Tuple[Optional[discord.Thread], str]:
    """(the forum post the interaction is in, "") when its user may lock and unlock it, else (None, why not)."""
    post = interaction.channel
    if not isinstance(post, discord.Thread) or not isinstance(post.parent, discord.ForumChannel):
        return None, "❌ Use this inside a forum post."
    if post.parent_id not in bot.post_locks.store.forums(_guild_id(interaction)):
        return None, (f"❌ Posts in <#{post.parent_id}> can't be locked. The server owner or an administrator can allow it "
                      "with `/postlock`.")
    if interaction.user.id != post.owner_id and not is_admin(interaction):
        return None, "❌ Only the person who made this post, the server owner or an administrator can lock it."
    return post, ""


def _missing_permissions(permissions: discord.Permissions) -> List[str]:
    """What the bot still needs to keep a post locked: deleting messages, and posting the notice."""
    needed = {"Manage Messages": permissions.manage_messages,
              "Send Messages in Posts": permissions.send_messages_in_threads}
    return [name for name, granted in needed.items() if not granted]


class PostLockPanel(AnsweringView):
    """The private panel of /postlock. In a post its user may lock: the lock button and the menu of who else may
    talk. For the server's owner and administrators, anywhere: the menu of the forums that allow locks.

    Each press checks the rights again (they, or the forum list, may have changed since the panel opened) and shows
    the panel anew from what is stored.
    """

    def __init__(self, bot: TranslateBot, interaction: discord.Interaction):
        super().__init__(timeout=PANEL_TIMEOUT_SECONDS)
        self._bot = bot
        self._store = bot.post_locks.store
        self._build(interaction)

    def _build(self, interaction: discord.Interaction) -> None:
        """Set `text` and the controls to the current state, as `interaction`'s user may see it."""
        self._shown_by = interaction  # its token can still edit the panel when it times out
        self.clear_items()
        guild, guild_id = interaction.guild, _guild_id(interaction)
        post, refusal = _own_post(self._bot, interaction)
        parts = []
        if post is not None:
            state = self._store.post(guild_id, post.id)
            self._locked = state is not None and state.locked
            parts.append(self._post_text(post))
            self._add_post_controls(guild, state)
        if is_admin(interaction):
            forums = [forum_id for forum_id in self._store.forums(guild_id) if guild.get_channel(forum_id) is not None]
            parts.append("**Forums where people can lock their own posts:** "
                         + (", ".join(f"<#{forum_id}>" for forum_id in forums) or "none yet. Pick some below."))
            if post is None and forums:
                parts.append("-# To lock a post, use `/postlock` inside it.")
            self._add_forum_menu(forums)
        elif post is None:
            parts.append(refusal)
        self.text = "\n\n".join(parts)

    def _post_text(self, post: discord.Thread) -> str:
        others = "anyone with Manage Threads"
        if self._locked:
            return (f"🔒 **This post is locked.** Only <@{post.owner_id}>, the people and roles picked below and {others} "
                    "can write here. Other messages are deleted.")
        return (f"🔓 **This post is open.** Locked, only <@{post.owner_id}>, the people and roles picked below and {others} "
                "can write here.")

    def _add_post_controls(self, guild: discord.Guild, state: Optional[PostLock]) -> None:
        button = discord.ui.Button(
            label="Unlock this post" if self._locked else "Lock this post", emoji="🔓" if self._locked else "🔒",
            style=discord.ButtonStyle.secondary if self._locked else discord.ButtonStyle.primary, row=0)
        button.callback = self._set_locked
        self.add_item(button)
        picked = [] if state is None else [
            discord.SelectDefaultValue(id=user_id, type=discord.SelectDefaultValueType.user) for user_id in sorted(state.users)
        ] + [
            discord.SelectDefaultValue(id=role_id, type=discord.SelectDefaultValueType.role) for role_id in sorted(state.roles)
            if guild.get_role(role_id) is not None
        ]
        self._people = discord.ui.MentionableSelect(
            placeholder="Who else can talk while it's locked?", min_values=0, max_values=POST_LOCK_PICKS,
            default_values=picked[:POST_LOCK_PICKS], row=1)
        self._people.callback = self._pick_people
        self.add_item(self._people)

    def _add_forum_menu(self, forums: List[int]) -> None:
        self._forums = discord.ui.ChannelSelect(
            placeholder="Forums where people can lock their own posts", min_values=0, max_values=POST_LOCK_PICKS,
            channel_types=[discord.ChannelType.forum, discord.ChannelType.media],
            default_values=[discord.SelectDefaultValue(id=forum_id, type=discord.SelectDefaultValueType.channel)
                            for forum_id in forums[:POST_LOCK_PICKS]], row=2)
        self._forums.callback = self._pick_forums
        self.add_item(self._forums)

    async def _show(self, interaction: discord.Interaction, note: str = "") -> None:
        """Show the panel as it is now, after a press (which is already acknowledged)."""
        self._build(interaction)
        if not self.children:
            self.stop()  # nothing left to press, so nothing to close when it would have timed out
        await interaction.edit_original_response(content=self.text + note, view=self if self.children else None,
                                                 allowed_mentions=discord.AllowedMentions.none())

    async def _set_locked(self, interaction: discord.Interaction) -> None:
        """The button does what it said when it was shown, even if someone else changed the lock meanwhile."""
        turn_on = not self._locked
        await interaction.response.defer()  # Discord waits 3 s for an answer; the notice may take longer
        post, _ = _own_post(self._bot, interaction)
        if post is None:
            await self._show(interaction)
            return
        if not turn_on:
            await self._bot.post_locks.unlock(post)
            await self._show(interaction, _save_note(self._store))
            return
        missing = _missing_permissions(interaction.app_permissions)
        if missing:
            names = " and ".join(f"**{name}**" for name in missing)
            await self._show(interaction, f"\n\n❌ I can't lock it yet: I need {names} here.")
            return
        posted = await self._bot.post_locks.lock(post)
        await self._show(interaction, _save_note(self._store))
        if not posted:
            await _followup(interaction, content="⚠️ The post is locked, but I couldn't post the notice in it.")

    async def _pick_people(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        post, _ = _own_post(self._bot, interaction)
        if post is None:
            await self._show(interaction)
            return
        roles = [picked.id for picked in self._people.values if isinstance(picked, discord.Role)]
        users = [picked.id for picked in self._people.values if not isinstance(picked, discord.Role)]
        self._store.pick(_guild_id(interaction), post.parent_id, post.id, users, roles)
        await self._show(interaction, _save_note(self._store))

    async def _pick_forums(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        if not is_admin(interaction):
            await self._show(interaction)
            return
        unlocked = self._store.set_forums(_guild_id(interaction), [forum.id for forum in self._forums.values])
        note = f"\n-# Unlocked {len(unlocked)} post(s) in forums you took off the list." if unlocked else ""
        await self._show(interaction, note + _save_note(self._store))
        for post_id, lock in unlocked.items():
            if lock.notice is not None:
                await self._bot.post_locks.delete_notice(self._bot.get_partial_messageable(post_id), lock.notice)

    async def on_timeout(self) -> None:
        """Take the controls away once they stop working."""
        try:
            await self._shown_by.edit_original_response(content="-# This panel has expired. Use `/postlock` for a new one.",
                                                        view=None)
        except discord.HTTPException as exc:
            logger.info("Could not close an expired /postlock panel: %s", exc)
