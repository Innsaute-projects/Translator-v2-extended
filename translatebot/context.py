"""Conversation context gathering and formatting for /ask and translation."""

from typing import Any, List, Sequence

import discord

from translatebot.config import CHARS_PER_TOKEN, cfg, logger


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


def _context_line(msg: discord.Message, with_embeds: bool) -> str:
    """The message's line in the prompt: "name: text", newlines flattened and the text cut to 500 characters."""
    text = (_context_text(msg, with_embeds) or "…").replace("\n", " ")[:500]
    return f"{msg.author.display_name}: {text}"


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


def _referenced_channel(message: discord.Message, reference: discord.MessageReference) -> Any:
    """Where a reply's target lives: this channel, or None if it points somewhere the bot can't read."""
    if not reference.channel_id or reference.channel_id == message.channel.id:
        return message.channel
    channel = message.guild.get_channel_or_thread(reference.channel_id) if message.guild else None
    return channel if isinstance(channel, discord.abc.Messageable) else None


async def _reply_chain(message: discord.Message, max_messages: int) -> List[discord.Message]:
    """The messages `message` replies to (at most `max_messages`), nearest first. Stops at the first one that
    can't be fetched."""
    chain: List[discord.Message] = []
    reference = message.reference
    while reference and reference.message_id and len(chain) < max_messages:
        channel = _referenced_channel(message, reference)
        if channel is None:
            break
        try:
            referenced = await channel.fetch_message(reference.message_id)
        except discord.HTTPException:
            break
        chain.append(referenced)
        reference = referenced.reference
    return chain


async def _preceding_messages(message: discord.Message, max_messages: int) -> List[discord.Message]:
    """The `max_messages` messages just before `message` in its channel, oldest first ([] if Discord refuses)."""
    try:
        return [m async for m in message.channel.history(limit=max_messages, before=message)][::-1]
    except discord.HTTPException:
        return []


async def gather_context(message: discord.Message, max_messages: int) -> List[discord.Message]:
    """The reply chain above `message`, or the messages just before it if it isn't a reply; at most
    `max_messages` (the server's MAX_CONTEXT_MESSAGES)."""
    chain = await _reply_chain(message, max_messages)
    context = chain[::-1] if chain else await _preceding_messages(message, max_messages)
    return _trim_oldest(context, max(200, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN))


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
