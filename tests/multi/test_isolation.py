"""Task 32 (multi-server M3): the isolation suite. Two servers, Alpha (111) and Beta (222), both activated, with
different settings, run through FakeDiscord on every path; each test asserts that nothing one server does or sets
reaches the other. What is shared on purpose (contract v2) is pinned too: the API key pool, `/ask`, the per-user
on-demand cooldown and IGNORED_USER_IDS.

A crossing the suite finds is not fixed here: its test is an `xfail(strict=True)` marked `finding("MS-<n>")`, listed in
tasks/task-32.report.md. Paths covered, by section: the auto pipeline (language, detection, prompt, context, batching,
queue packing, failure), edits, deletes, reactions and the cache revision, the output channel and alerts, the context
menu, `/translate`, `/config`, `/autotranslate`, `/glossary`, `/stats`, activation, `/ask`, the settings file."""
import asyncio
import json
import re

import pytest

import discord

from fakes.model import Reply
from translatebot.bot.core import TranslateBot
from translatebot.cache import BoundedDict
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."
GERMAN_4 = "Das Wetter war gestern wirklich schön, deshalb sind wir lange am Fluss spazieren gegangen."
ENGLISH = "Good morning everyone, I hope you all slept well and are ready for the big day ahead of us."
LOG = "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's fixed."
NO_ACCESS = "❌ Couldn't find that message, or you don't have access to it."


def finding(finding_id, **xfail):
    """The marker pair every confirmed finding carries (plan.md, Findings format)."""
    def apply(test):
        test = pytest.mark.finding(finding_id)(test)
        return pytest.mark.xfail(strict=True, reason=finding_id, **xfail)(test)
    return apply


def echo(prefix="EN: "):
    """Translates every batch or single request to prefix + text; English text comes from English, the rest from German."""
    def handle(request):
        entries = [{"id": item["id"], "translation": prefix + item["text"],
                    "source_language": "en" if item["text"].startswith("Good") else "de"} for item in request.items]
        return {"translations": entries} if "channels" in request.payload else dict(entries[0], id=None)
    return handle


def texts(channel):
    return [post.embed.description for post in channel.sent]


def into(request, language):
    """True when a request's system prompt asks for a translation into `language` (task 37, P1: "into English (en)")."""
    return re.search(rf"into [^\n(]*\({re.escape(language)}\)", request.system) is not None


def alpha(fd):
    return fd.channels[3001]


def beta(fd):
    return fd.channels[4001]


async def say_in(fd, guild_id, channel, text, user=206):
    return await fd.say(channel, fd.member_of(guild_id, user), text)


async def slash(fd, name, guild_id, channel_id, user_id, /, **options):
    interaction = fd.interaction(fd.member_of(guild_id, user_id), fd.channels[channel_id])
    await fd.command(name, interaction, **options)
    return interaction


def ephemeral(interaction):
    return [(s.kind, s.content, s.ephemeral) for s in interaction.sent]


def link(message):
    return f"https://discord.com/channels/{message.guild.id}/{message.channel.id}/{message.id}"


def hold_keys(bot):
    """Make the dispatcher wait for a key until the returned event is set (so work piles up in the queue)."""
    gate, real = asyncio.Event(), bot.api.acquire

    async def held():
        await gate.wait()
        return await real()
    bot.api.acquire = held
    return gate


# =====================================================================================================================
# The auto pipeline: what a server reads, sends and posts comes from its own settings
# =====================================================================================================================

async def test_each_server_translates_into_its_own_language(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "de")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)  # foreign for Alpha (en)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)  # already Beta's language: no call
    await say_in(fake_discord, 222, beta(fake_discord), ENGLISH)  # foreign for Beta
    await fake_discord.settle()
    assert texts(alpha(fake_discord)) == ["EN: " + GERMAN] and texts(beta(fake_discord)) == ["EN: " + ENGLISH]
    assert [into(r, "en") for r in fake_model.requests] == [True, False]
    assert into(fake_model.requests[1], "de")


async def test_the_glossary_and_personality_of_a_server_reach_only_its_own_calls(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    by_text = {r.items[0]["text"]: r for r in fake_model.requests}
    assert '"Kirito"' in by_text[GERMAN].system and '"GG"' in by_text[GERMAN].system
    assert "Nakama" not in by_text[GERMAN].system and "pirate" not in by_text[GERMAN].system
    assert '"Nakama"' in by_text[GERMAN_2].system and "pirate" in by_text[GERMAN_2].system
    assert "Kirito" not in by_text[GERMAN_2].system


@pytest.mark.parametrize("key, value, text", [
    ("MIN_TEXT_LENGTH", "500", GERMAN),
    ("DETECTION_SENSITIVITY", "-3", "on a encore perdu"),  # two of its words are common in English
])
async def test_detection_settings_are_per_server(flow_bot, fake_discord, fake_model, key, value, text):
    flow_bot.guild_config.set(222, key, value)
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), text)
    await say_in(fake_discord, 222, beta(fake_discord), text)
    await fake_discord.settle()
    assert texts(alpha(fake_discord)) == ["EN: " + text] and beta(fake_discord).sent == []
    assert len(fake_model.requests) == 1


async def test_context_size_is_per_server(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "MAX_CONTEXT_MESSAGES", "0")
    fake_model.handler = echo()
    for guild_id, channel, text in ((111, alpha(fake_discord), GERMAN), (222, beta(fake_discord), GERMAN_2)):
        for earlier in ("Hallo zusammen, schön euch zu sehen.", "Wie war euer Wochenende eigentlich?"):
            fake_discord.message(channel, fake_discord.member_of(guild_id, 205), earlier)
        await say_in(fake_discord, guild_id, channel, text)
    await fake_discord.settle()
    # Task 37 (P5): the earlier messages come as the transcript entries before the one with an "id".
    contexts = {r.items[0]["text"]: [e for e in r.transcripts[0] if "id" not in e] for r in fake_model.requests}
    assert contexts[GERMAN] == [{"author": "Mod", "text": "Hallo zusammen, schön euch zu sehen."},
                                {"author": "Mod", "text": "Wie war euer Wochenende eigentlich?"}]
    assert contexts[GERMAN_2] == []


async def test_a_servers_batch_window_does_not_delay_another_server(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "BATCH_WINDOW_SECONDS", "30")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.until(lambda: beta(fake_discord).sent)
    await asyncio.sleep(0.1)  # Alpha's window is 30 s: its message is still waiting
    assert texts(beta(fake_discord)) == ["EN: " + GERMAN_2] and alpha(fake_discord).sent == []
    assert len(fake_model.requests) == 1 and alpha(fake_discord).id in flow_bot._batches


async def test_a_packed_call_never_mixes_servers(flow_bot, fake_discord, fake_model):
    """Alpha, Beta, Alpha queued together while no key is free: two calls, each with one server's items and prompt."""
    flow_bot.guild_config.set(222, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    fake_model.handler = echo()
    gate = hold_keys(flow_bot)
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await say_in(fake_discord, 111, fake_discord.channels[3100], GERMAN_3)  # a thread of Alpha's #general
    await fake_discord.until(lambda: len(flow_bot._queue) == 3)
    gate.set()
    await fake_discord.settle()
    calls = {frozenset(item["text"] for item in r.items): r for r in fake_model.requests}
    assert set(calls) == {frozenset({GERMAN, GERMAN_3}), frozenset({GERMAN_2})}
    assert '"Kirito"' in calls[frozenset({GERMAN, GERMAN_3})].system and "pirate" not in calls[frozenset({GERMAN, GERMAN_3})].system
    assert '"Nakama"' in calls[frozenset({GERMAN_2})].system and "Kirito" not in calls[frozenset({GERMAN_2})].system
    assert texts(alpha(fake_discord)) == ["EN: " + GERMAN] and texts(beta(fake_discord)) == ["EN: " + GERMAN_2]
    assert texts(fake_discord.channels[3100]) == ["EN: " + GERMAN_3]


async def test_a_failed_call_of_one_server_leaves_the_other_untouched(flow_bot, fake_discord, fake_model, monkeypatch):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    fake_model.handler = echo()
    real = flow_bot.api.translate_batch

    async def alpha_breaks(items, target, glossary, **kwargs):
        if "Kirito" in glossary:
            raise RuntimeError("boom")
        return await real(items, target, glossary, **kwargs)
    monkeypatch.setattr(flow_bot.api, "translate_batch", alpha_breaks)
    menu_a = fake_discord.interaction(fake_discord.member_of(111, 201), alpha(fake_discord))
    menu_b = fake_discord.interaction(fake_discord.member_of(222, 202), beta(fake_discord))
    await fake_discord.context_menu("Translate", menu_a, fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), GERMAN))
    await fake_discord.context_menu("Translate", menu_b, fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 206), GERMAN_2))
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN_3)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_4)
    await fake_discord.settle()
    assert menu_a.last.content == "❌ Something went wrong while translating that. Please try again in a moment."
    assert menu_b.last.embed.description == "EN: " + GERMAN_2
    assert texts(beta(fake_discord)) == ["EN: " + GERMAN_4] and alpha(fake_discord).sent == []
    assert texts(log) == ["⚠️ A translation call failed: RuntimeError: boom"]
    assert own_log.sent == []


async def test_auto_translate_state_mutes_and_exclusions_are_per_server(flow_bot, fake_discord, fake_model):
    """Alpha mutes Chen (203) and has channel 3002 off; Beta has the server off and 4001 on."""
    fake_model.handler = echo()
    general_b = fake_discord.channels[4000]
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN, user=203)  # muted in Alpha
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2, user=203)  # not muted in Beta
    await say_in(fake_discord, 222, general_b, GERMAN_3)  # Beta's server switch is off
    await say_in(fake_discord, 111, fake_discord.channels[3000], GERMAN_4)  # Alpha's is on
    await fake_discord.settle()
    assert alpha(fake_discord).sent == [] and texts(beta(fake_discord)) == ["EN: " + GERMAN_2]
    assert general_b.sent == [] and texts(fake_discord.channels[3000]) == ["EN: " + GERMAN_4]


async def test_ignored_users_are_ignored_in_every_server(flow_bot, fake_discord, fake_model, set_constant):
    """IGNORED_USER_IDS is bot-wide on purpose (D3)."""
    set_constant("IGNORED_USER_IDS", {206})
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    assert fake_model.requests == [] and alpha(fake_discord).sent == [] and beta(fake_discord).sent == []


async def test_a_deleted_message_is_dropped_from_the_queue_without_touching_the_other_server(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    gate = hold_keys(flow_bot)
    gone = fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), GERMAN)
    kept = fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 206), GERMAN_2)
    menu_a = fake_discord.interaction(fake_discord.member_of(111, 201), alpha(fake_discord))
    menu_b = fake_discord.interaction(fake_discord.member_of(222, 202), beta(fake_discord))
    await fake_discord.context_menu("Translate", menu_a, gone)
    await fake_discord.context_menu("Translate", menu_b, kept)
    await fake_discord.until(lambda: len(flow_bot._queue) == 2)
    await fake_discord.delete(gone)
    assert [p.message.id for p, _ in flow_bot._queue] == [kept.id]
    gate.set()
    await fake_discord.settle()
    assert menu_a.last.content == "That message was deleted before it could be translated."
    assert menu_b.last.embed.description == "EN: " + GERMAN_2 and len(fake_model.requests) == 1


async def test_threads_follow_their_own_servers_translations_channel(flow_bot, fake_discord, fake_model):
    """Alpha uses a translations channel: its public thread posts there, its private thread keeps its translations.
    Beta has none: its thread posts in itself."""
    fake_discord.text_channel(fake_discord.guilds[111], 3900, "translations")
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3900")
    private = fake_discord.thread(alpha(fake_discord), 3200, "secret", private=True, members=[206])
    thread_b = fake_discord.thread(fake_discord.channels[4001], 3201 + 1000, "beta-thread")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, fake_discord.channels[3100], GERMAN)
    await say_in(fake_discord, 111, private, GERMAN_2)
    await say_in(fake_discord, 222, thread_b, GERMAN_3)
    await fake_discord.settle()
    assert texts(fake_discord.channels[3900]) == ["EN: " + GERMAN] and texts(private) == ["EN: " + GERMAN_2]
    assert texts(thread_b) == ["EN: " + GERMAN_3] and fake_discord.channels[3100].sent == []


async def test_the_env_migration_of_one_server_changes_nothing_in_the_other(flow_bot, fake_discord, fake_model, data_dir, set_constant):
    """WATCHED_CHANNEL_IDS and a dedicated channel name Alpha's channels: afterwards Alpha translates only 3001 and posts
    in its channel, while Beta (listed nothing) translates exactly as before."""
    (data_dir / "guild_config.json").write_text(json.dumps({"migrated_env": False, "guilds": {}}), encoding="utf-8")
    bot = TranslateBot()
    fake_discord.attach(bot, model=fake_model)
    fake_model.attach(bot, interval=0.0)
    await fake_discord.start()
    set_constant("WATCHED_CHANNEL_IDS", {3001})
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3002
    fake_model.handler = echo()
    before = (bot.settings_for(222), bot.auto_translate.settings(222), bot.glossary.terms(222))
    await bot.on_ready()
    assert (bot.guild_config.overrides(222), bot.auto_translate.settings(222), bot.glossary.terms(222)) == (
        {}, before[1], before[2])
    await bot.on_message(fake_discord.message(fake_discord.channels[3000], fake_discord.member_of(111, 206), GERMAN))
    await bot.on_message(fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 206), GERMAN_2))
    await bot.on_message(fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), GERMAN_3))
    await fake_discord.settle()
    assert texts(fake_discord.channels[3002]) == ["EN: " + GERMAN_3] and texts(beta(fake_discord)) == ["EN: " + GERMAN_2]
    assert fake_discord.channels[3000].sent == []


async def test_a_server_that_is_not_activated_gets_nothing_whatever_the_others_do(flow_bot, fake_discord, fake_model):
    """Gamma (333) has overrides in its own file entry but is not activated: no auto, reaction or menu translation, and
    its overrides never reach the activated servers."""
    fake_model.handler = echo()
    gamma = fake_discord.channels[5000]
    assert flow_bot.settings_for(333).TARGET_LANGUAGE == "ja" and flow_bot.settings_for(333).OUTPUT_MODE == "dedicated_channel"
    assert flow_bot.settings_for(111).OUTPUT_MODE == "same_channel" and flow_bot.settings_for(222).TARGET_LANGUAGE == "en"
    await say_in(fake_discord, 333, gamma, GERMAN)
    await fake_discord.react(fake_discord.message(gamma, fake_discord.member_of(333, 206), GERMAN_2), fake_discord.member_of(333, 100))
    menu = fake_discord.interaction(fake_discord.member_of(333, 205), gamma)
    await fake_discord.context_menu("Translate", menu, fake_discord.message(gamma, fake_discord.member_of(333, 206), GERMAN_3))
    await fake_discord.settle()
    assert fake_model.requests == [] and gamma.sent == []
    assert ephemeral(menu) == [("response", "This server must be activated with `/password` first.", True)]


# =====================================================================================================================
# Edits and deletes
# =====================================================================================================================

async def test_an_edit_is_translated_with_its_own_servers_settings(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    flow_bot.guild_config.set(222, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    fake_model.handler = echo()
    first = await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    second = await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    await fake_discord.edit(second, GERMAN_3)
    await fake_discord.settle()
    assert len(fake_model.requests) == 3 and into(fake_model.requests[2], "fr")
    assert "pirate" in fake_model.requests[2].system and "Nakama" in fake_model.requests[2].system
    assert len(alpha(fake_discord).sent) == 1 and len(beta(fake_discord).sent) == 2
    await fake_discord.edit(first, GERMAN_4)
    await fake_discord.settle()
    assert into(fake_model.requests[3], "en") and "pirate" not in fake_model.requests[3].system
    assert len(alpha(fake_discord).sent) == 2 and len(beta(fake_discord).sent) == 2


async def test_deleting_a_message_leaves_every_servers_translations(flow_bot, fake_discord, fake_model):
    """decisions.md W3-1: no translation is deleted with its message, in any server's output channel."""
    fake_discord.text_channel(fake_discord.guilds[111], 3900, "translations")
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3900")
    fake_model.handler = echo()
    first = await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    second = await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    shared, own = fake_discord.channels[3900], beta(fake_discord)
    assert len(shared.sent) == 1 and len(own.sent) == 1 and alpha(fake_discord).sent == []
    await fake_discord.delete(second)
    await fake_discord.delete(first)
    assert not own.sent[0].message.deleted and not shared.sent[0].message.deleted


# =====================================================================================================================
# Reactions and the cache revision
# =====================================================================================================================

async def test_the_translate_reaction_is_per_server(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "FORCE_TRANSLATE_EMOJI", "🈯")
    fake_model.handler = echo()
    off, general = fake_discord.channels[3002], fake_discord.channels[4000]
    m_a = fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN)
    m_b = fake_discord.message(general, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.react(m_a, fake_discord.member_of(111, 100), "🈯")  # Beta's emoji in Alpha: nothing
    await fake_discord.react(m_b, fake_discord.member_of(222, 100), "🌐")  # Alpha's emoji in Beta: nothing
    await fake_discord.settle()
    assert fake_model.requests == [] and off.sent == [] and general.sent == []
    await fake_discord.react(m_a, fake_discord.member_of(111, 201), "🌐")
    await fake_discord.react(m_b, fake_discord.member_of(222, 202), "🈯")
    await fake_discord.settle()
    assert texts(off) == ["EN: " + GERMAN] and texts(general) == ["EN: " + GERMAN_2]
    assert off.sent[0].embed.footer.text == "Requested by Ana via 🌐 reaction"
    assert general.sent[0].embed.footer.text == "Requested by Ben via 🈯 reaction"


async def test_the_translate_reaction_can_be_off_in_one_server_only(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "FORCE_TRANSLATE_EMOJI", "off")
    fake_model.handler = echo()
    off, general = fake_discord.channels[3002], fake_discord.channels[4000]
    await fake_discord.react(fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN), fake_discord.member_of(111, 100))
    await fake_discord.react(fake_discord.message(general, fake_discord.member_of(222, 206), GERMAN_2), fake_discord.member_of(222, 201))
    await fake_discord.settle()
    assert texts(off) == ["EN: " + GERMAN] and general.sent == []


async def test_a_change_in_one_server_does_not_retranslate_the_other_servers_reaction(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    off, general = fake_discord.channels[3002], fake_discord.channels[4000]
    m_a = fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN)
    m_b = fake_discord.message(general, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.react(m_a, fake_discord.member_of(111, 201))
    await fake_discord.react(m_b, fake_discord.member_of(222, 202))
    await fake_discord.settle()
    assert len(fake_model.requests) == 2
    await slash(fake_discord, "glossary add", 222, 4000, 205, term="Hakai")  # bumps Beta's revision only
    await fake_discord.react(m_a, fake_discord.member_of(111, 100))
    await fake_discord.settle()
    assert len(fake_model.requests) == 2 and len(off.sent) == 2  # Alpha's is still current: posted from the cache
    await fake_discord.react(m_b, fake_discord.member_of(222, 203))
    await fake_discord.settle()
    assert len(fake_model.requests) == 3 and '"Hakai"' in fake_model.requests[2].system and len(general.sent) == 2


async def test_a_servers_config_changes_stale_only_its_own_cache(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    message = fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), GERMAN)
    start = {gid: flow_bot.stats.get(gid)["cache_hits"] for gid in (111, 222)}

    def hits(guild_id):
        return flow_bot.stats.get(guild_id)["cache_hits"] - start[guild_id]

    async def translate_by(user_id):
        interaction = await slash(fake_discord, "translate message", 111, 3001, user_id, message=link(message))
        return interaction.last.embed.description
    assert await translate_by(201) == "EN: " + GERMAN and len(fake_model.requests) == 1
    for action, options in (("set", {"key": "TARGET_LANGUAGE", "value": "ja"}),
                            ("set", {"key": "TRANSLATION_NOTE_PERSONALITY", "value": "pirate"})):
        await slash(fake_discord, f"config {action}", 222, 4000, 205, **options)
    await slash(fake_discord, "glossary add", 222, 4000, 205, term="Hakai")
    assert await translate_by(202) == "EN: " + GERMAN and len(fake_model.requests) == 1  # a cache hit
    assert hits(111) == 1 and hits(222) == 0
    await slash(fake_discord, "glossary add", 111, 3000, 205, term="Hakai")  # Alpha's own change
    await translate_by(203)
    assert len(fake_model.requests) == 2 and '"Hakai"' in fake_model.requests[1].system


async def test_a_bot_wide_change_stales_every_servers_cache_once(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    messages = {}
    for guild_id, channel, user in ((111, 3001, 201), (222, 4001, 202)):
        messages[guild_id] = fake_discord.message(fake_discord.channels[channel], fake_discord.member_of(guild_id, 206), GERMAN)
        await slash(fake_discord, "translate message", guild_id, channel, user, message=link(messages[guild_id]))
    assert len(fake_model.requests) == 2
    await slash(fake_discord, "config set", 111, 3000, 100, key="TRANSLATION_NOTE_PERSONALITY", value="calm", scope="global")
    assert flow_bot.revision_for(111) == (1, 0) and flow_bot.revision_for(222) == (1, 0)
    for guild_id, channel, user in ((111, 3001, 203), (222, 4001, 204)):  # both re-translate, each under its own prompt
        await slash(fake_discord, "translate message", guild_id, channel, user, message=link(messages[guild_id]))
    assert len(fake_model.requests) == 4 and all("calm" in r.system for r in fake_model.requests[2:])


# =====================================================================================================================
# The output channel and alerts
# =====================================================================================================================

async def test_each_server_posts_where_its_own_output_mode_says(flow_bot, fake_discord, fake_model):
    """Alpha has a translations channel, Beta posts in place: the auto path and the reaction path."""
    fake_discord.text_channel(fake_discord.guilds[111], 3900, "translations")
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3900")
    fake_model.handler = echo()
    off, general = fake_discord.channels[3002], fake_discord.channels[4000]
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.react(fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN_3), fake_discord.member_of(111, 201))
    await fake_discord.react(fake_discord.message(general, fake_discord.member_of(222, 206), GERMAN_4), fake_discord.member_of(222, 202))
    await fake_discord.settle()
    assert sorted(texts(fake_discord.channels[3900])) == sorted(["EN: " + GERMAN, "EN: " + GERMAN_3])
    assert texts(beta(fake_discord)) == ["EN: " + GERMAN_2] and texts(general) == ["EN: " + GERMAN_4]
    assert alpha(fake_discord).sent == [] and off.sent == []


async def test_two_servers_with_their_own_translations_channels_never_share_one(flow_bot, fake_discord, fake_model):
    fake_discord.text_channel(fake_discord.guilds[111], 3900, "translations")
    fake_discord.text_channel(fake_discord.guilds[222], 4900, "translations")
    for guild_id, channel_id in ((111, 3900), (222, 4900)):
        flow_bot.guild_config.set(guild_id, "OUTPUT_MODE", "dedicated_channel")
        flow_bot.guild_config.set(guild_id, "TRANSLATIONS_CHANNEL_ID", str(channel_id))
    fake_model.handler = echo()
    gate = hold_keys(flow_bot)  # both servers' items wait together: one dispatch, two posts
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.until(lambda: len(flow_bot._queue) == 2)
    gate.set()
    await fake_discord.settle()
    assert texts(fake_discord.channels[3900]) == ["EN: " + GERMAN] and texts(fake_discord.channels[4900]) == ["EN: " + GERMAN_2]
    assert alpha(fake_discord).sent == [] and beta(fake_discord).sent == []


async def test_an_exclusion_in_one_server_keeps_the_other_servers_channel_in_use(flow_bot, fake_discord, fake_model):
    fake_discord.text_channel(fake_discord.guilds[111], 3900, "translations")
    fake_discord.text_channel(fake_discord.guilds[222], 4900, "translations")
    for guild_id, channel_id in ((111, 3900), (222, 4900)):
        flow_bot.guild_config.set(guild_id, "OUTPUT_MODE", "dedicated_channel")
        flow_bot.guild_config.set(guild_id, "TRANSLATIONS_CHANNEL_ID", str(channel_id))
    reply = await slash(fake_discord, "autotranslate exclude", 111, 3001, 205, excluded="on")
    assert reply.last.content.startswith("✅")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    assert texts(alpha(fake_discord)) == ["EN: " + GERMAN] and fake_discord.channels[3900].sent == []
    assert texts(fake_discord.channels[4900]) == ["EN: " + GERMAN_2] and beta(fake_discord).sent == []
    listing = await slash(fake_discord, "autotranslate list", 222, 4000, 205)
    assert "Excluded" not in " ".join(f.name for f in listing.last.embed.fields)


async def test_a_missing_translations_channel_in_one_server_does_not_silence_the_other(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    fake_discord.text_channel(fake_discord.guilds[222], 4900, "translations")
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "123")  # gone
    flow_bot.guild_config.set(222, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(222, "TRANSLATIONS_CHANNEL_ID", "4900")
    fake_model.handler = echo()
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    assert texts(alpha(fake_discord)) == ["EN: " + GERMAN] and texts(fake_discord.channels[4900]) == ["EN: " + GERMAN_2]
    assert texts(log) == [LOG]


async def test_a_translations_channel_of_another_server_is_never_posted_to(flow_bot, fake_discord, fake_model):
    """A hand-edited guild_config.json may name a channel of Alpha as Beta's translations channel: Beta posts in place."""
    log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    flow_bot.guild_config.set(222, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(222, "TRANSLATIONS_CHANNEL_ID", "3002")  # a channel of Alpha
    fake_model.handler = echo()
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN)
    await fake_discord.react(fake_discord.message(fake_discord.channels[4000], fake_discord.member_of(222, 206), GERMAN_2),
                             fake_discord.member_of(222, 201))
    await fake_discord.settle()
    assert texts(beta(fake_discord)) == ["EN: " + GERMAN] and texts(fake_discord.channels[4000]) == ["EN: " + GERMAN_2]
    assert fake_discord.channels[3002].sent == [] and texts(log) == [LOG]


async def test_alerts_go_to_the_log_channel_of_the_server_they_are_about(flow_bot, fake_discord, fake_model):
    """A post failure in Beta alerts Beta's own log; one in Alpha (no log of its own) the global log. Bot-wide alerts
    (a rejected API key) reach the global log only."""
    global_log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    from fakes import forbidden
    fake_model.handler = echo()
    for guild_id, channel in ((111, alpha(fake_discord)), (222, beta(fake_discord))):
        channel.raise_on["send"] = forbidden()
        await say_in(fake_discord, guild_id, channel, GERMAN)
        await fake_discord.settle()
    assert texts(own_log) == ["⚠️ Missing permission to send messages in <#4001>."]
    assert texts(global_log) == ["⚠️ Missing permission to send messages in <#3001>."]
    fake_model.handler = lambda request: Reply(status=401)
    await say_in(fake_discord, 222, fake_discord.channels[4001], GERMAN_3)
    await fake_discord.settle()
    assert len(texts(own_log)) == 1  # the bot-wide alerts (one per rejected key) went to the global log only
    assert [t for t in texts(global_log)[1:]] and all("was rejected (HTTP 401)" in t for t in texts(global_log)[1:])


async def test_a_log_channel_set_in_another_server_is_not_used(flow_bot, fake_discord):
    """A hand-edited guild_config.json may name a channel of another server: the global log is used instead."""
    global_log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "3002")  # a channel of Alpha
    assert await flow_bot.notify_log_channel("about Beta", 222)
    assert texts(global_log) == ["about Beta"] and fake_discord.channels[3002].sent == []


# =====================================================================================================================
# The context menu and /translate
# =====================================================================================================================

async def test_the_context_menu_uses_the_settings_of_the_menus_server(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    fake_model.handler = echo()
    menu_a = fake_discord.interaction(fake_discord.member_of(111, 201), alpha(fake_discord))
    menu_b = fake_discord.interaction(fake_discord.member_of(222, 202), beta(fake_discord))
    await fake_discord.context_menu("Translate", menu_a, fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), GERMAN))
    await fake_discord.context_menu("Translate", menu_b, fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 206), GERMAN_2))
    await fake_discord.settle()
    assert [into(r, "en") for r in fake_model.requests] == [True, False] and into(fake_model.requests[1], "fr")
    assert menu_a.last.ephemeral and menu_b.last.ephemeral and alpha(fake_discord).sent == [] and beta(fake_discord).sent == []
    assert "Kirito" in fake_model.requests[0].system and "Nakama" in fake_model.requests[1].system


async def test_translate_text_defaults_to_the_servers_language_glossary_and_personality(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    flow_bot.guild_config.set(222, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    fake_model.handler = echo()
    calls = {gid: flow_bot.stats.get(gid)["api_calls"] for gid in (111, 222)}
    await slash(fake_discord, "translate text", 111, 3000, 201, text="Danke schön")
    await slash(fake_discord, "translate text", 222, 4000, 202, text="Danke schön")
    a, b = fake_model.requests
    assert into(a, "en") and '"Kirito"' in a.system and "pirate" not in a.system and "Nakama" not in a.system
    assert into(b, "fr") and '"Nakama"' in b.system and "pirate" in b.system and "Kirito" not in b.system
    assert [flow_bot.stats.get(gid)["api_calls"] - calls[gid] for gid in (111, 222)] == [1, 1]


async def test_translate_message_uses_its_servers_glossary_and_personality(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    fake_model.handler = echo()
    for guild_id, channel_id, user_id, text in ((111, 3000, 201, GERMAN), (222, 4000, 202, GERMAN_2)):
        message = fake_discord.message(fake_discord.channels[channel_id], fake_discord.member_of(guild_id, 206), text)
        await slash(fake_discord, "translate message", guild_id, channel_id, user_id, message=link(message))
    a, b = fake_model.requests
    assert '"Kirito"' in a.system and "Nakama" not in a.system and "pirate" not in a.system
    assert '"Nakama"' in b.system and "Kirito" not in b.system and "pirate" in b.system


async def test_translate_message_cannot_read_another_servers_message(flow_bot, fake_discord, fake_model):
    """A user in both servers links Beta's message from Alpha (and by bare ID): not found, and no model call."""
    fake_model.handler = echo()
    foreign = fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 205), GERMAN)
    for given in (link(foreign), str(foreign.id)):
        reply = await slash(fake_discord, "translate message", 111, 3000, 206, message=given)
        assert reply.last.content == NO_ACCESS
        flow_bot.on_demand_cooldowns.clear()
    assert fake_model.requests == []


async def test_translate_range_cannot_read_another_servers_channel(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    foreign = [fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 205), t) for t in (GERMAN, GERMAN_2)]
    reply = await slash(fake_discord, "translate range", 111, 3000, 206, from_message=link(foreign[0]), to_message=link(foreign[1]))
    assert reply.last.content == "❌ Couldn't find that channel, or you don't have access to it."
    assert fake_model.requests == []
    assert flow_bot.range_queue_by_guild == {}


async def test_translate_range_uses_its_servers_language_and_glossary(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    fake_model.handler = echo()
    for guild_id, channel_id, user_id in ((111, 3000, 201), (222, 4000, 202)):
        channel = fake_discord.channels[channel_id]
        first = fake_discord.message(channel, fake_discord.member_of(guild_id, 205), GERMAN)
        last = fake_discord.message(channel, fake_discord.member_of(guild_id, 205), GERMAN_2)
        reply = await slash(fake_discord, "translate range", guild_id, channel_id, user_id,
                            from_message=link(first), to_message=link(last))
        assert reply.last.embed.author.name == f"Range: 2 messages → {'fr' if guild_id == 222 else 'en'}"
    a, b = fake_model.requests
    assert '"Kirito"' in a.system and "Nakama" not in a.system and '"Nakama"' in b.system and "Kirito" not in b.system


async def test_the_on_demand_cooldown_is_per_user_across_servers(flow_bot, fake_discord, fake_model):
    """Contract v2 D4: one 5 s cooldown per user, shared by every server and every on-demand path."""
    fake_model.handler = echo()
    first = await slash(fake_discord, "translate text", 111, 3000, 206, text="Danke schön")
    second = await slash(fake_discord, "translate text", 222, 4000, 206, text="Danke schön")
    other = await slash(fake_discord, "translate text", 222, 4000, 201, text="Danke schön")
    assert first.last.embed is not None and other.last.embed is not None
    assert re.fullmatch(r"⏱️ Please wait [1-5]s before using this command again\.", second.last.content)
    assert len(fake_model.requests) == 2


async def test_range_cooldown_follows_the_user_but_the_queue_cap_is_per_server(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    channel_a, channel_b = fake_discord.channels[3000], fake_discord.channels[4000]
    options = {}
    for guild_id, channel in ((111, channel_a), (222, channel_b)):
        messages = [fake_discord.message(channel, fake_discord.member_of(guild_id, 205), t) for t in (GERMAN, GERMAN_2)]
        options[guild_id] = {"from_message": link(messages[0]), "to_message": link(messages[1])}
    ok = await slash(fake_discord, "translate range", 111, 3000, 206, **options[111])
    again = await slash(fake_discord, "translate range", 222, 4000, 206, **options[222])  # the same user, 60 s cooldown
    assert ok.last.embed is not None and again.last.content.startswith("⏱️ Please wait")
    elsewhere = await slash(fake_discord, "translate range", 222, 4000, 201, **options[222])  # another user is free
    assert elsewhere.last.embed is not None and flow_bot.range_queue_by_guild == {}


async def test_the_range_queue_cap_is_per_server(flow_bot, fake_discord, fake_model):
    """Alpha fills its 2 slots: a third range of Alpha is refused, Beta's is not (and the bot-wide count adds up)."""
    gate, real = asyncio.Event(), flow_bot.api.translate_batch

    async def held(*args, **kwargs):
        await gate.wait()
        return await real(*args, **kwargs)
    flow_bot.api.translate_batch = held
    fake_model.handler = echo()
    options = {}
    for guild_id, channel_id in ((111, 3000), (222, 4000)):
        channel = fake_discord.channels[channel_id]
        messages = [fake_discord.message(channel, fake_discord.member_of(guild_id, 205), t) for t in (GERMAN, GERMAN_2)]
        options[guild_id] = {"from_message": link(messages[0]), "to_message": link(messages[1])}
    running = [asyncio.create_task(slash(fake_discord, "translate range", 111, 3000, uid, **options[111])) for uid in (201, 202)]
    await fake_discord.until(lambda: flow_bot.range_queue_by_guild.get(111) == 2)
    refused = await slash(fake_discord, "translate range", 111, 3000, 203, **options[111])
    assert refused.last.content == "⏱️ This server already has 2 range translations queued. Try again in a minute."
    other = asyncio.create_task(slash(fake_discord, "translate range", 222, 4000, 204, **options[222]))
    await fake_discord.until(lambda: flow_bot.range_queue_by_guild.get(222) == 1)
    assert flow_bot.range_queue_by_guild == {111: 2, 222: 1} and flow_bot.range_queue_size == 3
    gate.set()
    await asyncio.gather(*running, other)
    assert flow_bot.range_queue_by_guild == {} and flow_bot.range_queue_size == 0


# =====================================================================================================================
# /config, /autotranslate, /glossary, /stats
# =====================================================================================================================

async def test_config_set_show_and_reset_stay_in_their_server(flow_bot, fake_discord):
    reply = await slash(fake_discord, "config set", 111, 3000, 205, key="TARGET_LANGUAGE", value="ja")
    assert reply.last.content.endswith("applies to this server only.")
    other = await slash(fake_discord, "config show", 222, 4000, 205, key="TARGET_LANGUAGE")
    assert other.last.content.startswith("`TARGET_LANGUAGE`: `en` · default\n-# ")
    mine = await slash(fake_discord, "config show", 111, 3000, 205, key="TARGET_LANGUAGE")
    assert mine.last.content.startswith("`TARGET_LANGUAGE`: `ja` · this server\n-# ")
    await slash(fake_discord, "config set", 222, 4000, 205, key="TARGET_LANGUAGE", value="fr")
    await slash(fake_discord, "config reset", 111, 3000, 205, key="TARGET_LANGUAGE")
    assert (flow_bot.settings_for(111).TARGET_LANGUAGE, flow_bot.settings_for(222).TARGET_LANGUAGE) == ("en", "fr")
    assert cfg.TARGET_LANGUAGE == "en"


async def test_a_server_value_survives_a_bot_wide_change_and_the_other_server_follows_it(flow_bot, fake_discord):
    await slash(fake_discord, "config set", 111, 3000, 205, key="MIN_TEXT_LENGTH", value="12")
    reply = await slash(fake_discord, "config set", 222, 4000, 100, key="MIN_TEXT_LENGTH", value="3", scope="global")
    assert reply.last.content.endswith("it affects every server.")
    assert (flow_bot.settings_for(111).MIN_TEXT_LENGTH, flow_bot.settings_for(222).MIN_TEXT_LENGTH) == (12, 3)
    await slash(fake_discord, "config reset", 111, 3000, 205, key="MIN_TEXT_LENGTH")
    assert flow_bot.settings_for(111).MIN_TEXT_LENGTH == 3  # now inherits the bot-wide value


@pytest.fixture
def split_admin(fake_discord):
    """User 207: an administrator of Beta only, a plain member of Alpha."""
    fake_discord.member(fake_discord.guilds[111], 207, "Gina")
    fake_discord.member(fake_discord.guilds[222], 207, "Gina", admin=True)
    return 207


COMMANDS = [
    ("config set", {"key": "MIN_TEXT_LENGTH", "value": "3"}),
    ("config reset", {"key": "MIN_TEXT_LENGTH"}),
    ("config show", {}),
    ("autotranslate server", {"enabled": "off"}),
    ("autotranslate channel", {"enabled": "off"}),
    ("autotranslate exclude", {"excluded": "on"}),
    ("autotranslate mute", {"user": "member:206"}),
    ("autotranslate unmute", {"user": "member:203"}),
    ("autotranslate list", {}),
    ("glossary add", {"term": "Hakai"}),
    ("glossary remove", {"term": "GG"}),
]


@pytest.mark.parametrize("name, options", COMMANDS)
async def test_being_an_administrator_of_one_server_gives_no_rights_in_the_other(flow_bot, fake_discord, split_admin, name, options):
    options = {key: fake_discord.member_of(111, int(value.split(":")[1])) if str(value).startswith("member:") else value
               for key, value in options.items()}
    before = (flow_bot.auto_translate.dump(), flow_bot.glossary.dump(), flow_bot.mute.dump(), flow_bot.guild_config.dump())
    reply = await slash(fake_discord, name, 111, 3000, split_admin, **options)
    assert reply.last.ephemeral and "administrator" in reply.last.content
    assert before == (flow_bot.auto_translate.dump(), flow_bot.glossary.dump(), flow_bot.mute.dump(), flow_bot.guild_config.dump())


async def test_an_administrator_of_one_server_changes_that_server(flow_bot, fake_discord, split_admin):
    channels_a = flow_bot.auto_translate.settings(111)
    await slash(fake_discord, "autotranslate channel", 222, 4000, split_admin, enabled="off", channel=beta(fake_discord))
    await slash(fake_discord, "glossary add", 222, 4000, split_admin, term="Hakai")
    await slash(fake_discord, "config set", 222, 4000, split_admin, key="MIN_TEXT_LENGTH", value="3")
    assert flow_bot.auto_translate.settings(222) == (False, [(4001, False)]) and flow_bot.auto_translate.settings(111) == channels_a
    assert flow_bot.glossary.terms(222) == ["Nakama", "Hakai"] and flow_bot.glossary.terms(111) == ["Kirito", "GG"]
    assert flow_bot.guild_config.overrides(111) == {} and flow_bot.guild_config.overrides(222) == {"MIN_TEXT_LENGTH": "3"}


async def test_autotranslate_switches_mutes_and_lists_are_per_server(flow_bot, fake_discord):
    await slash(fake_discord, "autotranslate server", 111, 3000, 205, enabled="off")
    await slash(fake_discord, "autotranslate mute", 222, 4000, 205, user=fake_discord.member_of(222, 203), duration="2h")
    await slash(fake_discord, "autotranslate unmute", 222, 4000, 205, user=fake_discord.member_of(222, 204))
    assert flow_bot.auto_translate.settings(111)[0] is False and flow_bot.auto_translate.settings(222)[0] is False
    await slash(fake_discord, "autotranslate server", 222, 4000, 205, enabled="on")
    assert flow_bot.auto_translate.settings(111)[0] is False and flow_bot.auto_translate.settings(222)[0] is True
    assert [uid for uid, _ in flow_bot.mute.active(111)] == [203, 204]  # Beta's mute of 203 is Beta's only
    assert [uid for uid, _ in flow_bot.mute.active(222)] == [203]
    listing = (await slash(fake_discord, "autotranslate list", 111, 3000, 205)).last.embed
    values = {f.name.split(" (")[0]: f.value for f in listing.fields}
    assert values["Server-wide"] == "**OFF**" and "<#4001>" not in values["Channel overrides"]
    assert "<@203>" in values["Muted by a mod"] and "<@204>" in values["Muted by a mod"]


async def test_a_mute_reply_names_its_own_servers_emoji(flow_bot, fake_discord):
    flow_bot.guild_config.set(222, "FORCE_TRANSLATE_EMOJI", "🈯")
    a = await slash(fake_discord, "autotranslate mute", 111, 3000, 205, user=fake_discord.member_of(111, 206))
    b = await slash(fake_discord, "autotranslate mute", 222, 4000, 205, user=fake_discord.member_of(222, 206))
    assert "🌐 reaction" in a.last.content and "🈯 reaction" in b.last.content and "🌐" not in b.last.content


async def test_glossaries_are_per_server_and_so_are_their_caps(flow_bot, fake_discord, set_constant):
    set_constant("GLOSSARY_MAX_TERMS", 3)
    await slash(fake_discord, "glossary add", 111, 3000, 205, term="Hakai")  # Alpha: 3 of 3
    full = await slash(fake_discord, "glossary add", 111, 3000, 205, term="Mugiwara")
    assert full.last.content == "❌ The glossary is full (100 terms). Remove one first.".replace("100", "3")
    ok = await slash(fake_discord, "glossary add", 222, 4000, 205, term="Mugiwara")  # Beta: 2 of 3
    assert ok.last.content.startswith("✅")
    await slash(fake_discord, "glossary remove", 111, 3000, 205, term="Nakama")  # not Alpha's term
    assert flow_bot.glossary.terms(222) == ["Nakama", "Mugiwara"]
    listed = (await slash(fake_discord, "glossary list", 222, 4000, 206)).last.content
    assert "Nakama" in listed and "Kirito" not in listed


async def test_a_long_glossary_pages_in_its_own_server_only(flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = [f"term-{i:02d}-" + "x" * 35 for i in range(60)]
    long_one = (await slash(fake_discord, "glossary list", 111, 3000, 206)).last.content
    short_one = (await slash(fake_discord, "glossary list", 222, 4000, 206)).last.content
    assert long_one.endswith("-# Page 1 of 2. Use `page:` to see more.") and "Page" not in short_one
    second = (await slash(fake_discord, "glossary list", 111, 3000, 206, page=9)).last.content
    assert second.endswith("-# Page 2 of 2. Use `page:` to see more.") and "term-59" in second and "Nakama" not in second


async def test_every_servers_state_survives_a_restart_apart(flow_bot, fake_discord):
    await slash(fake_discord, "glossary add", 111, 3000, 205, term="Hakai")
    await slash(fake_discord, "config set", 222, 4000, 205, key="TARGET_LANGUAGE", value="fr")
    await slash(fake_discord, "autotranslate channel", 111, 3000, 205, enabled="off", channel=alpha(fake_discord))
    await slash(fake_discord, "autotranslate mute", 222, 4000, 205, user=fake_discord.member_of(222, 206), duration="2h")
    await slash(fake_discord, "autotranslate exclude", 222, 4000, 205, excluded="on", channel=beta(fake_discord))
    restarted = TranslateBot()
    for name in ("glossary", "guild_config", "auto_translate", "mute", "auth"):
        assert getattr(restarted, name).dump() == getattr(flow_bot, name).dump(), name
    assert restarted.glossary.terms(111)[-1] == "Hakai" and restarted.glossary.terms(222) == ["Nakama"]
    assert restarted.settings_for(222).TARGET_LANGUAGE == "fr" and restarted.settings_for(111).TARGET_LANGUAGE == "en"
    assert restarted.auto_translate.is_enabled(111, 3001) is False and restarted.auto_translate.is_enabled(222, 4001) is True
    assert restarted.mute.is_muted(222, 206) and not restarted.mute.is_muted(111, 206)
    assert restarted.auto_translate.excluded_channels(222) == [4001] and restarted.auto_translate.excluded_channels(111) == [3003]


async def test_stats_count_per_server(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo()
    before = {gid: flow_bot.stats.get(gid) for gid in (111, 222, 333)}
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN_2)
    await fake_discord.settle()
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_3)
    await fake_discord.settle()
    after = {gid: flow_bot.stats.get(gid) for gid in (111, 222, 333)}
    assert [after[gid]["total"] - before[gid]["total"] for gid in (111, 222, 333)] == [2, 1, 0]
    assert [after[gid]["by_language"].get("de", 0) - before[gid]["by_language"].get("de", 0) for gid in (111, 222)] == [2, 1]
    shown = (await slash(fake_discord, "stats", 222, 4000, 206)).last.embed
    assert shown.fields[0].value == str(after[222]["total"])


@pytest.mark.parametrize("name, options", [
    ("apikey add", {"url": "http://127.0.0.1:9/v1", "model": "m"}),
    ("apikey list", {}),
    ("apikey remove", {"name": "key1"}),
    ("password", {"password": "test-password"}),
    ("askaccess", {"enabled": True}),
    ("askallow", {"user": "user:206"}),
])
@pytest.mark.parametrize("guild_id, channel_id", [(111, 3000), (222, 4000)])
async def test_the_owners_utilities_are_the_bot_owners_in_every_server(flow_bot, fake_discord, name, options, guild_id, channel_id):
    """Administrators (205 owns both servers) share nothing of the owner's: keys, activation and /ask access."""
    options = {k: fake_discord.users[int(v.split(":")[1])] if str(v).startswith("user:") else v for k, v in options.items()}
    state = (flow_bot.keys.dump(), flow_bot.auth.dump(), flow_bot.ask_config.dump())
    reply = await slash(fake_discord, name, guild_id, channel_id, 205, **options)
    assert reply.last.content.startswith("Only the bot owner can") and reply.last.ephemeral
    assert state == (flow_bot.keys.dump(), flow_bot.auth.dump(), flow_bot.ask_config.dump())


@pytest.mark.parametrize("failure", [lambda: discord.NotFound(type("R", (), {"status": 404, "reason": ""})(), "Unknown Channel"),
                                     lambda: discord.InvalidData("Guild ID resolved to a different guild")],
                         ids=["not_found", "invalid_data"])
async def test_a_channel_of_another_server_is_refused_however_discord_answers(flow_bot, fake_discord, fake_model, failure):
    """Real discord.py raises InvalidData (not NotFound) when Guild.fetch_channel is given a channel of another server."""
    fake_model.handler = echo()
    foreign = [fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 205), t) for t in (GERMAN, GERMAN_2)]

    async def fetch_channel(channel_id, /):
        raise failure()
    fake_discord.guilds[111].fetch_channel = fetch_channel
    by_message = await slash(fake_discord, "translate message", 111, 3000, 206, message=link(foreign[0]))
    by_range = await slash(fake_discord, "translate range", 111, 3000, 201, from_message=link(foreign[0]), to_message=link(foreign[1]))
    assert by_message.last.content == NO_ACCESS
    assert by_range.last.content == "❌ Couldn't find that channel, or you don't have access to it."
    assert fake_model.requests == [] and flow_bot.range_queue_by_guild == {}


# =====================================================================================================================
# Activation, leaving, the settings file
# =====================================================================================================================

async def test_a_server_that_loses_the_bot_does_not_disturb_the_other_and_keeps_its_settings(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "TARGET_LANGUAGE", "ja")
    fake_model.handler = echo()
    await flow_bot.on_guild_remove(fake_discord.guilds[111])
    await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await say_in(fake_discord, 222, beta(fake_discord), GERMAN_2)
    await fake_discord.settle()
    assert alpha(fake_discord).sent == [] and texts(beta(fake_discord)) == ["EN: " + GERMAN_2]
    assert flow_bot.auth.is_authorized(222) and not flow_bot.auth.is_authorized(111)
    assert flow_bot.guild_config.overrides(111) == {"TARGET_LANGUAGE": "ja"} and flow_bot.glossary.terms(111) == ["Kirito", "GG"]
    await slash(fake_discord, "password", 111, 3000, 100, password="test-password")  # back: the settings are still there
    assert flow_bot.settings_for(111).TARGET_LANGUAGE == "ja"


async def test_activating_one_server_activates_no_other(flow_bot, fake_discord):
    refused = await slash(fake_discord, "config show", 333, 5000, 205)
    assert refused.last.content == "This server must be activated with `/password` first."
    await slash(fake_discord, "password", 333, 5000, 100, password="test-password")
    assert [flow_bot.auth.is_authorized(g) for g in (111, 222, 333)] == [True, True, True]
    assert (await slash(fake_discord, "config show", 333, 5000, 205, key="TARGET_LANGUAGE")).last.content.startswith("`TARGET_LANGUAGE`")
    assert flow_bot.guild_config.overrides(222) == {} and flow_bot.settings_for(333).TARGET_LANGUAGE == "ja"  # 333's own


async def test_the_settings_file_keeps_each_server_apart_and_a_bad_entry_hurts_only_its_own(make_bot, data_dir, caplog):
    (data_dir / "guild_config.json").write_text(json.dumps({"migrated_env": True, "guilds": {
        "111": {"TARGET_LANGUAGE": "ja", "MIN_TEXT_LENGTH": "not a number", "ENABLE_REASONING": "false"},
        "222": {"TARGET_LANGUAGE": "fr", "MIN_TEXT_LENGTH": "3"},
    }}), encoding="utf-8")
    bot = make_bot()
    assert bot.guild_config.overrides(111) == {"TARGET_LANGUAGE": "ja"}
    assert bot.guild_config.overrides(222) == {"TARGET_LANGUAGE": "fr", "MIN_TEXT_LENGTH": "3"}
    assert (bot.settings_for(111).MIN_TEXT_LENGTH, bot.settings_for(222).MIN_TEXT_LENGTH) == (8, 3)
    assert bot.settings_for(111).ENABLE_REASONING is True  # a bot-wide key is never a server's
    bot.guild_config.clear(111, "TARGET_LANGUAGE")
    again = TranslateBot()
    assert again.guild_config.overrides(111) == {} and again.guild_config.overrides(222) == bot.guild_config.overrides(222)


def test_a_snapshot_is_not_split_by_a_change_made_meanwhile(make_bot):
    bot = make_bot()
    bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    before = bot.settings_for(222)
    bot.guild_config.set(222, "TARGET_LANGUAGE", "ja")
    bot.bump_revision(222)
    assert (before.TARGET_LANGUAGE, before.revision) == ("fr", (0, 0))
    assert (bot.settings_for(222).TARGET_LANGUAGE, bot.settings_for(222).revision) == ("ja", (0, 1))
    assert bot.settings_for(111).revision == (0, 0)


# =====================================================================================================================
# /ask: bot-wide on purpose (the owner's feature); what must still not cross is a server's channel
# =====================================================================================================================

async def test_ask_is_one_quota_and_one_history_per_user_whatever_the_server(flow_bot, fake_discord, fake_model):
    flow_bot.ask_config.set_daily_limit(201, 2)
    fake_model.reply("one").reply("two")
    await slash(fake_discord, "ask", 111, 3000, 201, prompt="first", include_history=True)
    await slash(fake_discord, "ask", 222, 4000, 201, prompt="second", include_history=True)
    third = await slash(fake_discord, "ask", 111, 3000, 201, prompt="third")
    assert third.last.content == "📵 You've used all 2 of your `/ask` calls for today. They reset at midnight UTC."
    assert [m["content"] for m in fake_model.requests[1].messages[1:-1]] == ["first", "one"]
    assert flow_bot.ask_config.usage_counts[201] == 2 and 202 not in flow_bot.ask_config.usage_counts


async def test_ask_channel_history_is_the_asking_servers_channel_only(flow_bot, fake_discord, fake_model):
    fake_discord.message(alpha(fake_discord), fake_discord.member_of(111, 206), "secret of Alpha")
    fake_discord.message(beta(fake_discord), fake_discord.member_of(222, 206), "secret of Beta")
    fake_model.reply("ok", times=1)
    await slash(fake_discord, "ask", 222, 4001, 201, prompt="what was said?", channel_history=5)
    system = fake_model.requests[0].system
    assert "secret of Beta" in system and "secret of Alpha" not in system


# =====================================================================================================================
# Findings (crossings between servers; filed here, not fixed: task 32 writes tests only)
# =====================================================================================================================

async def test_the_remembered_messages_are_one_memory_shared_by_all_servers(flow_bot, fake_discord, fake_model):
    """MS-1, accepted (decisions.md 2026-12-17): the bot remembers the last MAX_TRACKED_MESSAGES translated messages
    (5000 by default, raised in .env), for all servers together. Scaled down to 3 here. Since decisions.md W3-1 no
    translation is deleted with its message, so the quiet server's translation stays either way."""
    flow_bot._translated = BoundedDict(3)
    fake_model.handler = echo()
    quiet = await say_in(fake_discord, 111, alpha(fake_discord), GERMAN)
    await fake_discord.settle()
    for text in (GERMAN_2, GERMAN_3, GERMAN_4):  # a busy Beta
        await say_in(fake_discord, 222, beta(fake_discord), text)
        await fake_discord.settle()
    assert len(alpha(fake_discord).sent) == 1 and len(beta(fake_discord).sent) == 3
    await fake_discord.delete(quiet)
    assert not alpha(fake_discord).sent[0].message.deleted  # forgotten: the accepted limit
