"""Conversation context gathering and formatting for /ask and translation."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import discord

from translatebot.config import CHARS_PER_TOKEN, IGNORED_USER_IDS, cfg, logger


# Older versions posted failures as embeds starting with these; they are not translations, so they never become context.
_LEGACY_FAILURE_PREFIXES = ("[translation ", "[empty translation]")


def _is_own_message(msg: discord.Message) -> bool:
    me = msg.guild.me if msg.guild else None
    return me is not None and msg.author.id == me.id


def _context_text(msg: discord.Message, with_embeds: bool = True) -> str:
    """A message's text; for the bot's own embed-only posts, the translation inside the embed."""
    if msg.content.strip() or not with_embeds:
        return msg.content
    if not _is_own_message(msg):
        return ""
    for embed in msg.embeds:
        description = (embed.description or "").strip()
        if description and not description.startswith(_LEGACY_FAILURE_PREFIXES):
            return description
    return ""


def author_name(user: Any) -> str:
    """How the prompts name a person: "server name/username" ("Half_Redacted/innsaute"), or just the username when
    the name they use in the server is the username itself."""
    display, username = user.display_name, user.name
    return username if display == username else f"{display}/{username}"


def _transcript_text(msg: discord.Message) -> str:
    """A context message's text in a transcript: _context_text, "…" when empty, cut to 500 characters."""
    return (_context_text(msg) or "…")[:500]


def _context_line(msg: discord.Message, with_embeds: bool) -> str:
    """The message's line in the prompt: "name: text", newlines flattened and the text cut to 500 characters."""
    text = (_context_text(msg, with_embeds) or "…").replace("\n", " ")[:500]
    return f"{author_name(msg.author)}: {text}"


def _context_length(msg: discord.Message, with_embeds: bool) -> int:
    """What the message adds to the formatted context: its line and the newline after it."""
    return len(_context_line(msg, with_embeds)) + 1


def _trim_oldest(messages: List[discord.Message], budget_chars: int, with_embeds: bool = True) -> List[discord.Message]:
    total = sum(_context_length(m, with_embeds) for m in messages)
    while messages and total > budget_chars:
        total -= _context_length(messages.pop(0), with_embeds)
    return messages


def format_context(messages: Sequence[discord.Message], with_embeds: bool = True) -> str:
    """One "name: text" line per message, newlines flattened and each text cut to 500 characters."""
    return "\n".join(_context_line(msg, with_embeds) for msg in messages)


@dataclass(frozen=True)
class ContextMessage:
    """A channel message shown to the model as context: its id (for time order and deduplication), its author's
    name (author_name), its transcript text, and whether its author is in IGNORED_USER_IDS (context only, never
    translated: decisions.md P7)."""
    message_id: int
    author: str
    text: str
    ignored: bool = False

    @classmethod
    def of(cls, msg: discord.Message) -> "ContextMessage":
        return cls(msg.id, author_name(msg.author), _transcript_text(msg), msg.author.id in IGNORED_USER_IDS)

    def entry(self) -> Dict[str, Any]:
        """The message's transcript entry."""
        entry: Dict[str, Any] = {"author": self.author, "text": self.text}
        if self.ignored:
            entry["ignored"] = True
        return entry


def channel_label(channel: Any) -> str:
    """A channel's name as the prompts give it; a thread is "<parent name> › <thread name>"."""
    name = getattr(channel, "name", None) or ""
    parent = getattr(channel, "parent", None) if isinstance(channel, discord.Thread) else None
    return f"{parent.name} › {name}" if parent is not None else name


def _referenced_channel(message: discord.Message, reference: discord.MessageReference) -> Any:
    """Where a reply's target lives: this channel, or None if it points somewhere the bot can't read."""
    if not reference.channel_id or reference.channel_id == message.channel.id:
        return message.channel
    channel = message.guild.get_channel_or_thread(reference.channel_id) if message.guild else None
    return channel if isinstance(channel, discord.abc.Messageable) else None


async def reply_quote(message: discord.Message, known: Sequence[discord.Message] = ()) -> str:
    """"name: text" of the message `message` replies to (its transcript text), or "" when it is not a reply or the
    message can't be read. It is fetched unless it is among the `known` messages of the same channel."""
    reference = message.reference
    if not (reference and reference.message_id):
        return ""
    channel = _referenced_channel(message, reference)
    if channel is None:
        return ""
    referenced = next((m for m in known if m.id == reference.message_id and channel is message.channel), None)
    if referenced is None:
        try:
            referenced = await channel.fetch_message(reference.message_id)
        except discord.HTTPException:
            return ""
    return f"{author_name(referenced.author)}: {_transcript_text(referenced)}"


async def _preceding_messages(message: discord.Message, max_messages: int) -> List[discord.Message]:
    """The `max_messages` messages just before `message` in its channel, oldest first ([] if Discord refuses)."""
    try:
        return [m async for m in message.channel.history(limit=max_messages, before=message)][::-1]
    except discord.HTTPException:
        return []


async def gather_context(message: discord.Message, max_messages: int) -> List[discord.Message]:
    """The `max_messages` messages just before `message` in its channel (the server's MAX_CONTEXT_MESSAGES), oldest
    first, whatever their language; [] if Discord refuses. Never trimmed to a budget (decisions.md P6)."""
    if max_messages <= 0:
        return []
    return await _preceding_messages(message, max_messages)


# count_between counts at most this many messages; a gap line then says "100+" (decisions.md P8).
GAP_COUNT_LIMIT = 100


async def count_between(channel: Any, after_id: int, before_id: int) -> Optional[int]:
    """How many messages of `channel` lie between the messages `after_id` and `before_id` (at most GAP_COUNT_LIMIT);
    None if Discord refuses."""
    try:
        return len([m async for m in channel.history(
            limit=GAP_COUNT_LIMIT, after=discord.Object(after_id), before=discord.Object(before_id))])
    except discord.HTTPException as exc:
        logger.warning("Couldn't count the messages left out of a transcript: %s", exc)
        return None


async def gather_channel_history(channel: Any, limit: int) -> List[discord.Message]:
    """Recent channel messages for /ask, oldest first, capped at half the context budget."""
    if channel is None or limit <= 0:
        return []
    try:
        recent = [m async for m in channel.history(limit=limit)]
    except discord.HTTPException as exc:
        logger.warning("Couldn't fetch channel history for /ask: %s", exc)
        return []
    budget = max(500, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN // 2)
    return _trim_oldest(recent[::-1], budget, with_embeds=False)
