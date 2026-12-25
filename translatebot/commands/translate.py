"""On-demand translation commands and the Translate context menu."""

import math
import time
from dataclasses import replace
from typing import Dict, List, Optional, Set, Tuple

import discord
from discord import app_commands

from translatebot.api.parsing import TranslationItem, batch_budget
from translatebot.bot.batching import PendingMessage
from translatebot.bot.core import TranslateBot, message_item, translation_item
from translatebot.bot.embeds import _followup, translation_embed
from translatebot.cache import TranslationResult
from translatebot.commands.helpers import _fetch_linked_message, _guild_id, _readable_channel, _require_activated
from translatebot.config import (
    CHARS_PER_TOKEN,
    IGNORED_USER_IDS,
    ITEM_OVERHEAD_CHARS,
    MAX_INPUT_CHARS,
    ON_DEMAND_COOLDOWN,
    RANGE_MAX_MESSAGES,
    RANGE_QUEUE_MAX,
    RANGE_QUEUE_PER_GUILD,
    RANGE_TRANSLATE_COOLDOWN,
    GuildSettings,
    cfg,
)
from translatebot.context import ContextMessage, channel_label, gather_context, reply_quote
from translatebot.text import _chunk_lines, _cut_markdown, _normalize_language_arg, _nothing_to_translate, _parse_message_link


def register(bot: TranslateBot) -> None:
    """Add the Translate context menu and the /translate group (message, text, range) to bot.tree."""
    # --- on-demand translation ---

    @bot.tree.context_menu(name="Translate")
    async def translate_menu(interaction: discord.Interaction, message: discord.Message):
        if not await _require_activated(interaction, bot):
            return
        if message.author.bot or not message.content.strip():
            await interaction.response.send_message("Nothing translatable in that message.", ephemeral=True)
            return
        if message.author.id in IGNORED_USER_IDS:
            await interaction.response.send_message("❌ I don't translate messages from this user.", ephemeral=True)
            return
        guild_id = _guild_id(interaction)
        settings = bot.settings_for(guild_id)
        cached = bot.cache.get(message, settings.TARGET_LANGUAGE, settings.revision)
        if cached is None:  # the on-demand cooldown is charged only when a model call follows
            wait = bot.claim_on_demand(interaction.user.id, ON_DEMAND_COOLDOWN)
            if wait > 0:
                await interaction.response.send_message(
                    f"⏱️ Please wait {max(1, math.ceil(wait))}s before using this command again.", ephemeral=True)
                return
        await interaction.response.defer(ephemeral=True)
        if cached:
            bot.stats.record_cache_hit(guild_id)
            await _followup(interaction, embed=translation_embed(cached, message.content, settings.TARGET_LANGUAGE, message, "🔦 "))
            return
        # Not cached: the dispatcher translates it with the next batch and answers this interaction then.
        await bot._enqueue(PendingMessage(message, forced=True, interactions=[interaction]))

    translate_group = app_commands.Group(
        name="translate", description="Translate a message, typed text or a range of messages (ephemeral).",
    )

    @translate_group.command(name="message", description="Translate one message (ephemeral). Optionally ask a question about it.")
    @app_commands.describe(
        message="Link to a message (right-click → Copy Message Link), or its ID",
        language="Target language (defaults to the server's configured language)",
        query="Optional — ask something about it, e.g. 'what does xD mean?'",
    )
    async def translate_message_command(
        interaction: discord.Interaction, message: str, language: Optional[str] = None, query: Optional[str] = None,
    ):
        await _run_translate(bot, interaction, message.strip(), None, (query or "").strip(), language or "")

    @translate_group.command(name="text", description="Translate typed or pasted text (ephemeral). Optionally ask a question about it.")
    @app_commands.describe(
        text="The text to translate",
        language="Target language (defaults to the server's configured language)",
        query="Optional — ask something about it, e.g. 'what does xD mean?'",
    )
    async def translate_text_command(
        interaction: discord.Interaction, text: str, language: Optional[str] = None, query: Optional[str] = None,
    ):
        await _run_translate(bot, interaction, None, text.strip(), (query or "").strip(), language or "")

    @translate_group.command(name="range", description=f"Translate a range of messages (ephemeral). Up to {RANGE_MAX_MESSAGES} messages.")
    @app_commands.describe(
        from_message="Start message link or ID",
        to_message="End message link or ID",
        language="Target language (defaults to the server's configured language)",
    )
    async def translate_range_command(
        interaction: discord.Interaction, from_message: str, to_message: str, language: Optional[str] = None,
    ):
        if not await _require_activated(interaction, bot):
            return
        target, language_error = _normalize_language_arg(language)
        if language_error:
            await interaction.response.send_message(language_error, ephemeral=True)
            return
        user_id = interaction.user.id
        now = time.monotonic()
        last_used = bot.range_cooldowns.get(user_id, float("-inf"))
        if now - last_used < RANGE_TRANSLATE_COOLDOWN:
            remaining = math.ceil(RANGE_TRANSLATE_COOLDOWN - (now - last_used))
            await interaction.response.send_message(f"⏱️ Please wait {remaining}s before using this command again.", ephemeral=True)
            return
        if bot.range_queue_size >= RANGE_QUEUE_MAX:
            await interaction.response.send_message(
                f"⏱️ The range-translate queue is full ({RANGE_QUEUE_MAX} pending). Try again in a minute.", ephemeral=True
            )
            return

        guild_id = _guild_id(interaction)
        if bot.range_queue_by_guild.get(guild_id, 0) >= RANGE_QUEUE_PER_GUILD:
            await interaction.response.send_message(
                f"⏱️ This server already has {RANGE_QUEUE_PER_GUILD} range translations queued. Try again in a minute.",
                ephemeral=True,
            )
            return

        # Charge the cooldown and take a queue slot (global and the server's) before the slow work, so parallel calls
        # can't slip past either check; the cooldown is refunded when nothing was translated (bad input or API failure).
        bot.range_cooldowns[user_id] = now
        bot.range_queue_size += 1
        bot.range_queue_by_guild[guild_id] = bot.range_queue_by_guild.get(guild_id, 0) + 1
        refund = True
        try:
            await interaction.response.defer(ephemeral=True)
            refund = not await _translate_range(bot, interaction, from_message, to_message, target)
        finally:
            bot.range_queue_size -= 1
            if bot.range_queue_by_guild[guild_id] <= 1:
                del bot.range_queue_by_guild[guild_id]
            else:
                bot.range_queue_by_guild[guild_id] -= 1
            if refund and bot.range_cooldowns.get(user_id) == now:  # not if a later range has charged it since
                bot.range_cooldowns[user_id] = last_used

    bot.tree.add_command(translate_group)


async def _run_translate(bot: TranslateBot, interaction: discord.Interaction, link: Optional[str], text: Optional[str],
                         query: str, language: str) -> None:
    """Shared body of /translate message (`text` None) and /translate text (`link` None): check the input, then
    translate a linked message or typed text."""
    if not await _require_activated(interaction, bot):
        return
    settings = bot.settings_for(interaction.guild_id)
    target, language_error = _normalize_language_arg(language)
    target = target or settings.TARGET_LANGUAGE
    if language_error:
        await interaction.response.send_message(language_error, ephemeral=True)
        return
    if link == "" or text == "":  # the subcommand's own option was blank (Discord only checks it is present)
        await interaction.response.send_message(
            "❌ Provide a `message` (link or ID)." if text is None else "❌ Provide some `text` to translate.", ephemeral=True
        )
        return
    text = text or ""
    if len(text) > MAX_INPUT_CHARS:
        await interaction.response.send_message(
            f"❌ That's too long — please keep `text` under {MAX_INPUT_CHARS} characters.", ephemeral=True
        )
        return
    # The one on-demand cooldown, charged before the slow work; given back when no model call is made.
    user_id = interaction.user.id
    previous = bot.on_demand_cooldowns.get(user_id)
    wait = bot.claim_on_demand(user_id, ON_DEMAND_COOLDOWN)
    stamp = bot.on_demand_cooldowns.get(user_id)  # what our claim wrote
    if wait:
        await interaction.response.send_message(
            f"⏱️ Please wait {max(1, math.ceil(wait))}s before using this command again.", ephemeral=True
        )
        return
    refund = True
    try:
        await interaction.response.defer(ephemeral=True)
        guild_id = _guild_id(interaction)

        source: Optional[discord.Message] = None
        if link:
            source = await _fetch_linked_message(interaction, link)
            if source is None:
                return
            if source.author.id in IGNORED_USER_IDS:
                await _followup(interaction, content="❌ I don't translate messages from this user.")
                return
            if not source.content.strip():
                await _followup(interaction, content="❌ That message has no text to translate.")
                return
            text = source.content
        refund = False

        result = await _translate_text_or_message(bot, interaction, source, text, target, query, settings)
    finally:
        if refund and bot.on_demand_cooldowns.get(user_id) == stamp:  # not if another path has stamped it since
            if previous is None:
                bot.on_demand_cooldowns.pop(user_id, None)
            else:
                bot.on_demand_cooldowns[user_id] = previous
    if result.failed:
        await _followup(interaction, content="❌ Translation failed, try again in a moment.")
    elif result.skipped and not query:
        await _followup(interaction, content=_nothing_to_translate(target))
    else:
        await _followup(interaction, embed=translation_embed(result, text, target, source))
        bot.stats.record_translation(guild_id, result.source_language)


async def _translate_text_or_message(bot: TranslateBot, interaction: discord.Interaction,
                                     source: Optional[discord.Message], text: str, target: str, query: str,
                                     settings: GuildSettings) -> TranslationResult:
    """A plain linked message goes through the bot's cached path; typed text, or any query, is one direct API call
    (with the server's `settings`). Typed text goes alone, with no author and no context."""
    if source and not query:
        return await bot.translate_message(source, target, settings)
    guild_id = _guild_id(interaction)
    if source:
        item = await translation_item(source, settings.MAX_CONTEXT_MESSAGES)
    else:
        item = TranslationItem(text, channel=channel_label(interaction.channel), server=interaction.guild.name)
    return await bot.api.translate_single(
        item, target, bot.glossary.terms(guild_id), query=query, personality=settings.TRANSLATION_NOTE_PERSONALITY,
        max_context=settings.MAX_CONTEXT_MESSAGES, on_sent=lambda: bot.stats.record_api_call(guild_id),
    )


async def _translate_range(bot: TranslateBot, interaction: discord.Interaction, from_message: str,
                           to_message: str, target: str) -> bool:
    """Translate the range into `target` ("" = the server language). Returns False if nothing was translated
    because of bad input or API failure (so the cooldown is refunded)."""
    fetched = await _fetch_range(interaction, from_message, to_message)
    if fetched is None:
        return False
    # Never translated; they stay in the transcript as context marked "ignored" (decisions.md P7).
    messages = [m for m in fetched if m.author.id not in IGNORED_USER_IDS]
    if not messages:
        await _followup(interaction, content="❌ I don't translate the users who wrote the messages in that range.")
        return False

    guild_id = _guild_id(interaction)
    settings = bot.settings_for(guild_id)
    target = target or settings.TARGET_LANGUAGE
    glossary_terms = bot.glossary.terms(guild_id)
    personality = settings.TRANSLATION_NOTE_PERSONALITY
    if not await _range_fits_budget(interaction, messages, target, glossary_terms, personality,
                                    settings.MAX_CONTEXT_MESSAGES):
        return False

    translated, failed = await _translate_range_messages(bot, fetched, messages, target, glossary_terms, guild_id,
                                                         settings)
    if not translated and failed:
        await _followup(interaction, content="❌ Translation failed, try again in a moment.")
        return False
    if not translated:
        await _followup(interaction, content=_nothing_to_translate(target))
        return True
    await _send_range(interaction, _range_lines(fetched, translated, failed), target, len(failed))
    for msg in messages:  # each translation shown counts in /stats, as for /translate message
        if msg.id in translated:
            bot.stats.record_translation(guild_id, translated[msg.id].source_language)
    return True


async def _fetch_range(interaction: discord.Interaction, from_message: str,
                       to_message: str) -> Optional[List[discord.Message]]:
    """The messages between two links (inclusive) of one channel, oldest first.

    Sends the error itself and returns None when the links, the channel or the size of the range are unusable.
    """
    start, end = _parse_message_link(from_message), _parse_message_link(to_message)
    if not start or not end:
        await _followup(interaction, content="❌ Couldn't parse message IDs from those links.")
        return None
    if (start[0] or interaction.channel_id) != (end[0] or interaction.channel_id):  # a bare ID is this channel's
        await _followup(interaction, content="❌ Both messages must be in the same channel.")
        return None
    low, high = sorted((start[1], end[1]))
    channel = await _readable_channel(interaction, start[0])
    if channel is None:
        await _followup(interaction, content="❌ Couldn't find that channel, or you don't have access to it.")
        return None
    try:
        # One extra message tells "exactly the limit" apart from "too many".
        messages = [
            m async for m in channel.history(
                limit=RANGE_MAX_MESSAGES + 1, after=discord.Object(low - 1), before=discord.Object(high + 1)
            )
        ]
    except (discord.HTTPException, AttributeError) as exc:
        await _followup(interaction, content=f"❌ Couldn't fetch messages: {exc}")
        return None
    if not messages:
        await _followup(interaction, content="❌ No messages found in that range.")
        return None
    if len(messages) > RANGE_MAX_MESSAGES:
        await _followup(interaction, content=f"❌ That range has more than {RANGE_MAX_MESSAGES} messages. Please shorten it.")
        return None
    messages.sort(key=lambda m: m.id)
    return messages


async def _range_fits_budget(interaction: discord.Interaction, messages: List[discord.Message], target: str,
                             glossary_terms: List[str], personality: str, max_context: int) -> bool:
    """The whole range goes to the model in one batch, so its messages must fit one batch's budget (the context
    before it is not counted: it is never refused, decisions.md P6). Sends the refusal itself."""
    total_chars = sum(len(m.content) + ITEM_OVERHEAD_CHARS for m in messages)
    budget_chars = batch_budget(target, glossary_terms, personality, max_context)
    if total_chars <= budget_chars:
        return True
    fit_count = int(len(messages) * budget_chars / total_chars)
    await _followup(interaction, content=(
        f"❌ That range is ~{total_chars} chars (~{total_chars // CHARS_PER_TOKEN} tokens), "
        f"but the cap is {budget_chars} chars (~{cfg.MAX_CONTEXT_TOKENS} tokens).\n"
        f"Roughly the last **{fit_count}** messages would fit. Please shorten the range."
    ))
    return False


async def _translate_range_messages(bot: TranslateBot, fetched: List[discord.Message], messages: List[discord.Message],
                                    target: str, glossary_terms: List[str], guild_id: int,
                                    settings: GuildSettings) -> Tuple[Dict[int, TranslationResult], Set[int]]:
    """Translations by message id (cache first, then one batch call for the rest) and the ids that failed, with
    the command's snapshot of the server's `settings` (personality, context size, cache revision). The call sends
    one transcript: the MAX_CONTEXT_MESSAGES before the range, then the whole range (`fetched`, ignored users'
    messages included as context), the uncached ones of `messages` marked."""
    revision = settings.revision
    translated: Dict[int, TranslationResult] = {}
    uncached = []
    for msg in messages:
        if not msg.content.strip():
            continue
        cached = bot.cache.get(msg, target, revision)
        if cached:
            bot.stats.record_cache_hit(guild_id)
            translated[msg.id] = cached
        else:
            uncached.append(msg)

    failed: Set[int] = set()
    if uncached:
        results = await bot.api.translate_batch(
            await _range_items(uncached, fetched, settings.MAX_CONTEXT_MESSAGES), target, glossary_terms,
            personality=settings.TRANSLATION_NOTE_PERSONALITY, max_context=settings.MAX_CONTEXT_MESSAGES,
            on_sent=lambda: bot.stats.record_api_call(guild_id),
        )
        for msg, result in zip(uncached, results):
            if result.failed:
                failed.add(msg.id)
            if not (result.failed or result.skipped):
                bot.cache.put(msg.id, msg.content, target, result, revision)
                translated[msg.id] = result
    return translated, failed


async def _range_items(uncached: List[discord.Message], fetched: List[discord.Message],
                       max_context: int) -> List[TranslationItem]:
    """An item per uncached message, each with everything before it in the transcript as context: the
    `max_context` messages before the range, then the range (`fetched`) up to it."""
    shown = await gather_context(fetched[0], max_context) + fetched
    context = [ContextMessage.of(msg) for msg in shown]
    position = {msg.id: index for index, msg in enumerate(shown)}
    items = []
    for msg in uncached:
        before = position[msg.id]
        item = message_item(msg, context[:before], await reply_quote(msg, shown))
        items.append(replace(item, requested=True))
    return items


def _range_lines(messages: List[discord.Message], translated: Dict[int, TranslationResult],
                 failed: Set[int]) -> List[str]:
    """One line per message of the range, in order: its translation, or its own text and why there is none."""
    return [f"**{msg.author.display_name}:** {_range_text(msg, translated.get(msg.id), msg.id in failed)}"
            for msg in messages]


def _range_text(msg: discord.Message, result: Optional[TranslationResult], failed: bool) -> str:
    """What follows the author's name in a range line."""
    if msg.author.id in IGNORED_USER_IDS:
        return "*(I don't translate this user)*"
    if result:
        note = f" *({_cut_markdown(result.note, 100)})*" if result.note else ""
        return f"{_cut_markdown(result.translation, 200)}{note}"
    original = " ".join(msg.content.split())
    if not original:
        return "*(no text)*"
    return f"{_cut_markdown(original, 200)} *({'translation failed' if failed else 'nothing to translate'})*"


async def _send_range(interaction: discord.Interaction, lines: List[str], target: str, failed: int) -> None:
    """Post the lines as embeds: the header on the first, the failure count (if any) on the last."""
    chunks = _chunk_lines(lines)
    for index, chunk in enumerate(chunks):
        embed = discord.Embed(description=chunk, color=discord.Color.blurple())
        if index == 0:
            embed.set_author(name=f"Range: {len(lines)} messages → {target}")
        if failed and index == len(chunks) - 1:
            embed.set_footer(text=f"{failed} message(s) couldn't be translated. Try again in a moment.")
        await _followup(interaction, embed=embed)
