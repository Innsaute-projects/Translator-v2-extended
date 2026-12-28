"""The /postlock command: a private panel to lock a forum post, pick who may still talk in it and, for server admins,
choose the forums where posts can be locked and those where every new post is."""

import asyncio
from typing import Awaitable, Callable, List, Optional, Tuple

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


def _in_forum_post(interaction: discord.Interaction) -> bool:
    """True inside a post of a forum (or media) channel, not in a thread of another channel."""
    return isinstance(interaction.channel, discord.Thread) and isinstance(interaction.channel.parent, discord.ForumChannel)


def _own_post(bot: TranslateBot, interaction: discord.Interaction) -> Tuple[Optional[discord.Thread], str]:
    """(the forum post the interaction is in, "") when its user may lock and unlock it, else (None, why not)."""
    post = interaction.channel
    if not _in_forum_post(interaction):
        return None, "❌ Use this inside a forum post."
    if post.parent_id not in bot.post_locks.store.forums(_guild_id(interaction)):
        return None, (f"❌ Posts in <#{post.parent_id}> can't be locked. The server owner or an administrator can allow it "
                      "with `/postlock`.")
    if interaction.user.id != post.owner_id and not is_admin(interaction):
        return None, "❌ Only the person who made this post, the server owner or an administrator can lock it."
    return post, ""


def _missing_permissions(permissions: discord.Permissions) -> List[str]:
    """What the bot still needs to keep a post locked: seeing and deleting messages, and posting the notice."""
    needed = {"View Channel": permissions.view_channel, "Manage Messages": permissions.manage_messages,
              "Send Messages in Posts": permissions.send_messages_in_threads}
    return [name for name, granted in needed.items() if not granted]


class _PanelMessage:
    """The message a panel is shown in. Each press replaces its panel by a new one, one press at a time, so two quick
    presses both count and the message ends up showing the latest state. The replaced panel works until Discord has the
    new one."""

    def __init__(self):
        self.panel: Optional["PostLockPanel"] = None  # the one it shows
        self.changing = asyncio.Lock()


class PostLockPanel(AnsweringView):
    """The private panel of /postlock. In a post its user may lock: the lock button and the menu of who else may
    talk. For the server's owner and administrators, anywhere: the menus of the forums that allow locks and of those
    that lock every new post by themselves.

    A panel never changes: it shows what was stored when it was made, as `interaction`'s user may see it. Each press
    checks the rights again (they, or the forum list, may have changed since) and shows a new panel in its place.
    """

    def __init__(self, bot: TranslateBot, interaction: discord.Interaction, message: Optional[_PanelMessage] = None):
        super().__init__(timeout=PANEL_TIMEOUT_SECONDS)
        self._bot = bot
        self._store = bot.post_locks.store
        self._shown_by = interaction  # its token can still edit the panel when it times out
        self._message = message or _PanelMessage()
        if message is None:
            self._message.panel = self
        guild, guild_id = interaction.guild, _guild_id(interaction)
        post, refusal = _own_post(self._bot, interaction)
        parts = []
        if post is not None:
            state = self._store.post(guild_id, post.id)
            self._locked = state is not None and state.locked
            parts.append(self._post_text(post))
            if self._locked and state.notice is None:
                parts.append("-# The notice with the button isn't in the post any more. Unlock and lock again to bring it back.")
            self._add_post_controls(guild, state)
        if is_admin(interaction):
            forums, auto = ([forum_id for forum_id in ids if guild.get_channel(forum_id) is not None]
                            for ids in (self._store.forums(guild_id), self._store.auto_forums(guild_id)))
            parts.append("**Forums where people can lock their own posts:** "
                         + (", ".join(f"<#{forum_id}>" for forum_id in forums) or "none yet. Pick some below."))
            parts.append("**Forums where every new post is locked right away:** "
                         + (", ".join(f"<#{forum_id}>" for forum_id in auto) or "none."))
            if post is None and _in_forum_post(interaction):
                parts.insert(0, refusal)
            elif post is None and forums:
                parts.append("-# To lock a post, use `/postlock` inside it.")
            self._forums = self._add_forum_menu("Forums where people can lock their own posts", forums, 2, self._pick_forums)
            self._auto = self._add_forum_menu("Forums where every new post is locked", auto, 3, self._pick_auto)
        elif post is None:
            parts.append(refusal)
        self.text = "\n\n".join(parts)

    def _post_text(self, post: discord.Thread) -> str:
        others = "server admins"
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

    def _add_forum_menu(self, placeholder: str, forums: List[int], row: int,
                        callback: Callable[[discord.Interaction], Awaitable[None]]) -> discord.ui.ChannelSelect:
        menu = discord.ui.ChannelSelect(
            placeholder=placeholder, min_values=0, max_values=POST_LOCK_PICKS,
            channel_types=[discord.ChannelType.forum, discord.ChannelType.media],
            default_values=[discord.SelectDefaultValue(id=forum_id, type=discord.SelectDefaultValueType.channel)
                            for forum_id in forums[:POST_LOCK_PICKS]], row=row)
        menu.callback = callback
        self.add_item(menu)
        return menu

    async def _show(self, interaction: discord.Interaction, note: str = "") -> None:
        """Show the state as it is now, after a press (which is already acknowledged)."""
        async with self._message.changing:
            panel = PostLockPanel(self._bot, interaction, self._message)
            await interaction.edit_original_response(content=panel.text + note, view=panel if panel.children else None,
                                                     allowed_mentions=discord.AllowedMentions.none())
            self._message.panel.stop()
            self._message.panel = panel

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
            await _followup(interaction, content="⚠️ The post is locked, but I couldn't post the notice in it. Unlock and "
                                                 "lock it again to retry.")

    async def _pick_people(self, interaction: discord.Interaction) -> None:
        picks = self._people.values
        await interaction.response.defer()
        post, _ = _own_post(self._bot, interaction)
        if post is None:
            await self._show(interaction)
            return
        roles = [picked.id for picked in picks if isinstance(picked, discord.Role)]
        users = [picked.id for picked in picks if not isinstance(picked, discord.Role)]
        self._store.pick(_guild_id(interaction), post.parent_id, post.id, users, roles)
        await self._show(interaction, _save_note(self._store))

    async def _pick_forums(self, interaction: discord.Interaction) -> None:
        picks = self._forums.values
        await interaction.response.defer()
        if not is_admin(interaction):
            await self._show(interaction)
            return
        unlocked = self._store.set_forums(_guild_id(interaction), [forum.id for forum in picks])
        note = f"\n-# Unlocked {len(unlocked)} post(s) in forums you took off the list." if unlocked else ""
        await self._show(interaction, note + _save_note(self._store))
        for post_id, lock in unlocked.items():
            if lock.notice is not None:
                await self._bot.post_locks.delete_notice(self._bot.get_partial_messageable(post_id), lock.notice)

    async def _pick_auto(self, interaction: discord.Interaction) -> None:
        picks = {forum.id for forum in self._auto.values}
        await interaction.response.defer()
        if not is_admin(interaction):
            await self._show(interaction)
            return
        guild_id = _guild_id(interaction)
        if len(picks.union(self._store.forums(guild_id))) > POST_LOCK_PICKS:
            await self._show(interaction, f"\n\n❌ Posts can be locked in at most {POST_LOCK_PICKS} forums. Take one off the "
                                          "first list, then try again.")
            return
        self._store.set_auto_forums(guild_id, picks)
        await self._show(interaction, _save_note(self._store))

    async def on_timeout(self) -> None:
        """Take the controls away once they stop working."""
        try:
            await self._shown_by.edit_original_response(content="-# This panel has expired. Use `/postlock` for a new one.",
                                                        view=None)
        except discord.HTTPException as exc:
            logger.info("Could not close an expired /postlock panel: %s", exc)
