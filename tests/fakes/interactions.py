"""Fake slash-command interactions (task 4). Plain classes: the bot never isinstance-checks an Interaction."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import discord

from fakes.discord_fakes import DM_PERMISSIONS, Sent, _as_embeds, _check_payload, _raise_if_set, not_found


class FakeInteractionResponse:
    """interaction.response: one send_message() or defer(), then is_done() is True (a second one raises)."""

    def __init__(self, interaction: "FakeInteraction"):
        self._interaction = interaction
        self._done = False
        self.deferred = False
        self.deferred_ephemeral: Optional[bool] = None

    def is_done(self) -> bool:
        return self._done

    def _claim(self, method: str) -> None:
        _raise_if_set(self._interaction, method)
        if self._done:
            raise discord.InteractionResponded(self._interaction)

    async def send_message(self, content: Any = None, *, embed=None, embeds=None, ephemeral: bool = False,
                           **kwargs: Any) -> None:
        self._claim("response.send_message")
        embeds = _as_embeds(embed, embeds)
        _check_payload(None if content is None else str(content), embeds)
        self._done = True
        self._interaction._record("response", content, embeds, ephemeral, kwargs)

    async def defer(self, *, ephemeral: bool = False, thinking: bool = False) -> None:
        self._claim("response.defer")
        self._done, self.deferred, self.deferred_ephemeral = True, True, ephemeral
        self._interaction._record("defer", None, [], ephemeral, {"thinking": thinking})


class FakeFollowup:
    """interaction.followup: send() works only after the interaction was answered or deferred (else 404)."""

    def __init__(self, interaction: "FakeInteraction"):
        self._interaction = interaction

    async def send(self, content: Any = None, *, embed=None, embeds=None, ephemeral: bool = False,
                   wait: bool = False, **kwargs: Any) -> None:
        interaction = self._interaction
        _raise_if_set(interaction, "followup.send")
        if not interaction.response.is_done():
            raise not_found("Unknown Webhook")
        embeds = _as_embeds(embed, embeds)
        _check_payload(None if content is None else str(content), embeds)
        shown = ephemeral
        first_after_defer = interaction.response.deferred and not any(s.kind == "followup" for s in interaction.sent)
        if first_after_defer:
            shown = bool(interaction.response.deferred_ephemeral)  # Discord edits the "thinking…" message
        sent = interaction._record("followup", content, embeds, shown, dict(kwargs, requested_ephemeral=ephemeral))
        return sent.message if wait else None


class FakeInteraction:
    """A slash-command or context-menu interaction by `user` in `channel` (None for a DM).

    `sent` lists everything the bot answered (response, defer, followups) as Sent records, in order.
    Non-ephemeral answers also appear as bot messages in the channel's history, as on Discord.
    """

    def __init__(self, world: Any, user: Any, channel: Any = None, *, permissions: Optional[discord.Permissions] = None):
        self.world = world
        self.client = world.bot
        self.user = user
        self.channel = channel
        self.channel_id = channel.id if channel is not None else None
        self.guild = getattr(channel, "guild", None)
        self.guild_id = self.guild.id if self.guild is not None else None
        if permissions is None:
            permissions = channel.permissions_for(user) if self.guild is not None else DM_PERMISSIONS
        self.permissions = permissions
        self.id = world.next_snowflake()
        self.type = discord.InteractionType.application_command
        self.locale = discord.Locale.american_english
        self.guild_locale = discord.Locale.american_english if self.guild is not None else None
        self.command: Any = None
        self.error: Optional[BaseException] = None  # set when the command callback raised
        self.response = FakeInteractionResponse(self)
        self.followup = FakeFollowup(self)
        self.sent: List[Sent] = []
        # "response.send_message", "response.defer", "followup.send", "edit_original_response"
        self.raise_on: Dict[str, BaseException] = {}
        me = self.guild.me if self.guild is not None else None
        self.app_permissions = channel.permissions_for(me) if me is not None else DM_PERMISSIONS

    async def edit_original_response(self, *, content: Any = None, **kwargs: Any) -> None:
        """The bot edits its answer (for a button or menu: the message it is on). Recorded as kind "edit"."""
        _raise_if_set(self, "edit_original_response")
        if not self.response.is_done():
            raise not_found("Unknown Webhook")
        _check_payload(None if content is None else str(content), [])
        self.sent.append(Sent("edit", self, None if content is None else str(content), [], True, None, kwargs))

    @property
    def created_at(self):
        return discord.utils.snowflake_time(self.id)

    @property
    def replies(self) -> List[Sent]:
        """The answers a user can see (everything except the defer)."""
        return [s for s in self.sent if s.kind != "defer"]

    @property
    def last(self) -> Sent:
        replies = self.replies
        if not replies:
            raise AssertionError(f"the bot never answered interaction {self.id} ({getattr(self.command, 'name', '?')})")
        return replies[-1]

    def _record(self, kind: str, content: Any, embeds: List[discord.Embed], ephemeral: bool, extra: Dict[str, Any]) -> Sent:
        message = None
        if kind != "defer" and not ephemeral and self.channel is not None:
            author = self.guild.me if self.guild is not None else self.world.bot_user
            message = self.world.message(self.channel, author, "" if content is None else str(content), embeds=embeds)
        sent = Sent(kind, self, None if content is None else str(content), list(embeds), ephemeral, message, extra)
        self.sent.append(sent)
        self.world.sent.append(sent)
        return sent

    def __repr__(self) -> str:
        return f"<FakeInteraction id={self.id} user={self.user.id} channel={self.channel_id} command={getattr(self.command, 'name', None)!r}>"
