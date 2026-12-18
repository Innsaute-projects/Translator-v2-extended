"""Task 27 (multi-server M2a): server-scope keys, the revision per server, the translations channel per server (A2),
and IGNORED_USER_IDS on every path of the pipeline (D3). Each test runs two
servers, 111 and 222. Log routing (BH-BT-3) and the on-demand cooldown (D4) are in tests/regress/test_bt_3_*, _9_*."""
from fakes.model import echo_translator
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."
ALERT = "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's fixed."


def _dedicated(bot, guild_id, channel_id):
    bot.guild_config.set(guild_id, "OUTPUT_MODE", "dedicated_channel")
    bot.guild_config.set(guild_id, "TRANSLATIONS_CHANNEL_ID", str(channel_id))


def _texts(channel):
    return [post.embed.description for post in channel.sent]


# --- 3.3: `server` keys are the server's override, else the built-in default ---

def test_server_keys_never_inherit_the_global_value(make_bot):
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3002  # a .env value of a server key is never inherited
    bot = make_bot()
    _dedicated(bot, 222, 4000)
    s111, s222 = bot.settings_for(111), bot.settings_for(222)
    assert (s111.OUTPUT_MODE, s111.TRANSLATIONS_CHANNEL_ID, s111.source("OUTPUT_MODE")) == ("same_channel", None, "default")
    assert (s222.OUTPUT_MODE, s222.TRANSLATIONS_CHANNEL_ID, s222.source("OUTPUT_MODE")) == ("dedicated_channel", 4000, "server")


# --- 3.4: revision per server (BH-BT-8, BH-ST-15) ---

async def test_a_change_in_one_server_makes_only_its_own_cache_stale(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    m111 = fake_discord.message(fake_discord.channels[3002], fake_discord.member_of(111, 206), GERMAN)
    m222 = fake_discord.message(fake_discord.channels[4000], fake_discord.member_of(222, 206), GERMAN_2)
    for message, guild_id in ((m111, 111), (m222, 222)):
        await flow_bot.translate_message(message, "en", flow_bot.settings_for(guild_id))
    flow_bot.bump_revision(222)
    assert flow_bot.cache.get(m111, "en", flow_bot.revision_for(111)) is not None
    assert flow_bot.cache.get(m222, "en", flow_bot.revision_for(222)) is None
    flow_bot.bump_revision()  # a bot-wide change: every server
    assert flow_bot.cache.get(m111, "en", flow_bot.revision_for(111)) is None


# --- A2: the translations channel belongs to its server; unusable means the source channel, plus an alert ---

async def test_a_missing_translations_channel_falls_back_in_its_own_server_only(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    _dedicated(flow_bot, 111, 123)  # unknown channel
    shared = fake_discord.text_channel(fake_discord.guilds[222], 4950, "translations")
    _dedicated(flow_bot, 222, 4950)
    fake_model.handler = echo_translator("EN: ")
    alpha, beta = fake_discord.channels[3001], fake_discord.channels[4001]
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.settle()
    assert _texts(alpha) == ["EN: " + GERMAN] and _texts(log) == [ALERT]
    assert _texts(shared) == ["EN: " + GERMAN_2] and beta.sent == []


async def test_a_translations_channel_of_another_server_is_not_used(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    _dedicated(flow_bot, 222, 3002)  # a channel of 111
    fake_model.handler = echo_translator("EN: ")
    beta = fake_discord.channels[4001]
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.settle()
    assert _texts(beta) == ["EN: " + GERMAN] and fake_discord.channels[3002].sent == []
    assert _texts(log) == [ALERT]


async def test_each_server_is_alerted_about_its_own_missing_channel(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    _dedicated(flow_bot, 111, 123)
    _dedicated(flow_bot, 222, 123)  # the same unknown id: still one alert per server
    fake_model.handler = echo_translator("EN: ")
    for channel_id, guild_id in ((3001, 111), (4001, 222), (3001, 111)):
        await fake_discord.say(fake_discord.channels[channel_id], fake_discord.member_of(guild_id, 206), GERMAN)
        await fake_discord.settle()
    assert _texts(log) == [ALERT] and _texts(own_log) == [ALERT]


# --- D3: IGNORED_USER_IDS are never translated (auto, edit, reaction, menu) ---

async def test_ignored_users_are_never_translated(flow_bot, fake_discord, fake_model, set_constant):
    fake_model.handler = echo_translator("EN: ")
    alpha, off, beta = fake_discord.channels[3001], fake_discord.channels[3002], fake_discord.channels[4001]
    translated = await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: alpha.sent)
    await fake_discord.settle()
    set_constant("IGNORED_USER_IDS", {206})
    calls = len(fake_model.requests)
    await fake_discord.edit(translated, GERMAN_2)  # edit
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)  # auto
    await fake_discord.react(fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN_3),
                             fake_discord.member_of(111, 205))  # reaction
    menu = fake_discord.interaction(fake_discord.member_of(222, 201), beta)
    await fake_discord.context_menu("Translate", menu, fake_discord.message(beta, fake_discord.member_of(222, 206), GERMAN))
    await fake_discord.settle()
    assert len(fake_model.requests) == calls and len(alpha.sent) == 1 and off.sent == [] and beta.sent == []
    assert [(s.kind, s.content, s.ephemeral) for s in menu.sent] == [
        ("response", "❌ I don't translate messages from this user.", True)]
