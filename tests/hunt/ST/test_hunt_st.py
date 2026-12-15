"""Bug hunt ST (task 11): stores, cache, context, API keys. Passing tests pin correct behaviour; xfail tests are findings."""
import json
import os
import stat
import time
import types

import discord
import pytest

from fakes.discord_fakes import not_found
from translatebot import config, context
from translatebot.api.keys import ApiKey, ApiKeyStore
from translatebot.cache import TranslationCache, TranslationResult
from translatebot.config import cfg
from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore
from translatebot.stores.usage import AskConfigStore, StatsStore


def finding(finding_id, **xfail):
    """The marker pair every confirmed finding carries (plan.md, Findings format)."""
    def apply(test):
        test = pytest.mark.finding(finding_id)(test)
        return pytest.mark.xfail(strict=True, reason=finding_id, **xfail)(test)
    return apply


def _fail_replace(monkeypatch):
    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)


# -- persistence: JsonStore ----------------------------------------------------------------------------------------------

@finding("BH-ST-1", raises=AssertionError)
def test_a_save_creates_the_data_directory_when_it_is_missing(tmp_path, monkeypatch):
    """A fresh checkout has no data/ (it is git-ignored and nothing creates it): every save then fails."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    store = GuildAuthStore()
    store.authorize(5)
    assert (tmp_path / "data" / "authorized_servers.json").exists()


@finding("BH-ST-2", raises=AssertionError)
def test_an_unreadable_file_stays_recoverable_after_the_next_save(data_dir):
    path = data_dir / "authorized_servers.json"
    path.write_text('{"authorized_guild_ids": [111, 222,', encoding="utf-8")  # a half-written file
    store = GuildAuthStore()
    store.authorize(5)
    kept = [p for p in data_dir.iterdir() if p != path and "[111, 222," in p.read_text(encoding="utf-8")]
    assert kept, "the old content is gone: nothing in data/ still holds it"


@finding("BH-ST-3", raises=AssertionError)
def test_a_file_with_a_utf8_bom_loads(data_dir):
    """Windows editors add a BOM when a file is edited by hand; json.loads then rejects the text."""
    (data_dir / "authorized_servers.json").write_text(json.dumps({"authorized_guild_ids": [111]}), encoding="utf-8-sig")
    assert GuildAuthStore().guild_ids == {111}


@finding("BH-ST-4", raises=AssertionError)
def test_one_bad_entry_does_not_discard_the_other_keys(data_dir):
    good = {"name": "key1", "url": "http://x", "api_key": "s", "model": "m"}
    (data_dir / "api_keys.json").write_text(json.dumps({"keys": [good, {"name": "broken"}]}), encoding="utf-8")
    assert [key.name for key in ApiKeyStore().keys] == ["key1"]


@finding("BH-ST-5", raises=TypeError)
def test_a_key_with_a_non_numeric_interval_cannot_break_the_dispatcher(data_dir):
    entry = {"name": "key1", "url": "http://x", "api_key": "s", "model": "m", "interval": "2"}
    (data_dir / "api_keys.json").write_text(json.dumps({"keys": [entry]}), encoding="utf-8")
    for key in ApiKeyStore().keys:
        key.ready_at()  # TypeError today (str + float); ApiClient.acquire calls it for every idle key


_GUILD_STORES = {
    "glossary.json": (GlossaryStore, "guilds", {"111": ["kirito"]}, {"abc": ["x"]}),
    "translate_mute.json": (MuteStore, "mutes", {"111": {"203": None}}, {"abc": {"1": None}}),
    "auto_translate.json": (AutoTranslateStore, "guilds", {"111": {"enabled": False, "channels": {}}}, {"abc": {"enabled": False}}),
}


@finding("BH-ST-6", raises=AssertionError)
@pytest.mark.parametrize("filename", sorted(_GUILD_STORES))
def test_one_bad_guild_entry_does_not_discard_every_guild(data_dir, filename):
    store_class, attribute, valid, broken = _GUILD_STORES[filename]
    (data_dir / filename).write_text(json.dumps({**valid, **broken}), encoding="utf-8")
    assert 111 in getattr(store_class(), attribute)


@finding("BH-ST-7", raises=AssertionError)
def test_a_failed_save_is_visible_to_the_caller(data_dir, monkeypatch):
    """/password answers 'activated' and the log says 'has been authorized' even when nothing could be written."""
    store = GuildAuthStore()
    _fail_replace(monkeypatch)
    try:
        result = store.authorize(5)
    except OSError:
        return
    assert result is False


@finding("BH-ST-10", raises=AssertionError)
def test_the_api_key_file_is_not_readable_by_other_users(data_dir):
    old = os.umask(0o022)  # a typical default
    try:
        ApiKeyStore().add(ApiKey("key9", "http://x", "sk-secret", "m"))
    finally:
        os.umask(old)
    assert stat.S_IMODE((data_dir / "api_keys.json").stat().st_mode) & 0o077 == 0


@finding("BH-ST-17", raises=AssertionError)
def test_an_api_key_object_does_not_print_its_secret():
    assert "sk-secret" not in repr(ApiKey("key1", "http://x", "sk-secret", "m"))


def test_a_save_replaces_the_file_whole_and_leaves_no_tmp_file(data_dir):
    GuildAuthStore().authorize(5)
    assert json.loads((data_dir / "authorized_servers.json").read_text(encoding="utf-8"))["authorized_guild_ids"] == [5, 111, 222]
    assert not list(data_dir.glob("*.tmp"))


def test_a_failed_save_keeps_the_old_file_intact(data_dir, monkeypatch):
    before = (data_dir / "authorized_servers.json").read_text(encoding="utf-8")
    store = GuildAuthStore()
    _fail_replace(monkeypatch)
    assert store.save() is False
    assert (data_dir / "authorized_servers.json").read_text(encoding="utf-8") == before


# -- cache ---------------------------------------------------------------------------------------------------------------

@finding("BH-ST-14", raises=AssertionError)
def test_an_entry_too_big_for_the_cache_does_not_flush_the_others():
    cache = TranslationCache(max_entries=100, max_chars=100)
    for message_id in range(1, 5):
        cache.put(message_id, "a" * 10, "en", TranslationResult("b" * 10), 0)
    cache.put(99, "x" * 200, "en", TranslationResult("y" * 200), 0)  # alone larger than the whole cache
    assert len(cache) == 4


def test_cache_entries_are_per_language_and_dropped_after_an_edit():
    cache = TranslationCache()
    cache.put(1, "hola", "en", TranslationResult("hi"), 3)
    assert cache.get(types.SimpleNamespace(id=1, content="hola"), "fr", 3) is None
    assert cache.get(types.SimpleNamespace(id=1, content="hola!"), "en", 3) is None
    assert len(cache) == 0 and cache.total_chars == 0


def test_a_result_stored_under_an_old_revision_is_never_served_after_a_bump():
    cache = TranslationCache()
    cache.put(1, "hola", "en", TranslationResult("hi"), 3)  # a call that began before the bump finishes after it
    assert cache.get(types.SimpleNamespace(id=1, content="hola"), "en", 4) is None


@finding("BH-ST-15", raises=AssertionError)
async def test_a_glossary_change_in_one_server_does_not_empty_the_cache_of_every_server(flow_bot, fake_discord, fake_model):
    """bot.bump_revision() is one global counter; TranslationCache.get drops any entry of another revision."""
    message = fake_discord.message(fake_discord.channels[3001], fake_discord.member_of(111, 206), "Guten Morgen, wie geht es euch allen?")
    fake_model.reply_json({"translation": "Good morning, how are you all?", "source_language": "de"})
    result = await flow_bot.translate_message(message, "English")  # a guild-111 message, now cached
    assert not (result.failed or result.skipped), result
    assert flow_bot.cache.get(message, "English", flow_bot.revision) is not None
    mod = fake_discord.member_of(222, 205)
    await fake_discord.command("glossary add", fake_discord.interaction(mod, fake_discord.channels[4000]), term="Foo")  # guild 222
    assert flow_bot.cache.get(message, "English", flow_bot.revision) is not None


# -- context -------------------------------------------------------------------------------------------------------------

def _long_messages(fake_discord, count, length):
    channel = fake_discord.channels[3000]
    frieda = fake_discord.member_of(111, 206)
    return [fake_discord.message(channel, frieda, "x" * length) for _ in range(count)], channel


@finding("BH-ST-13", raises=AssertionError)
async def test_context_trimming_counts_what_the_prompt_will_contain(fake_discord):
    """format_context cuts every line to 500 characters, but the budget is spent on the full text."""
    messages, channel = _long_messages(fake_discord, 3, 2000)
    cfg.MAX_CONTEXT_TOKENS = 600  # 2400 characters of budget; the three formatted lines need about 1550
    asker = fake_discord.message(channel, fake_discord.member_of(111, 206), "and this?")  # not a reply: context = preceding messages
    kept = await context.gather_context(asker)
    assert len(context.format_context(kept)) <= 2400 and len(kept) >= 3


def test_trimming_drops_the_oldest_messages_first(fake_discord):
    messages, _ = _long_messages(fake_discord, 3, 100)
    one = len(messages[0].author.display_name) + 100 + 4
    assert context._trim_oldest(list(messages), 2 * one) == messages[1:]


async def test_gather_context_falls_back_to_preceding_messages_when_the_reply_target_is_unreadable(fake_discord):
    channel = fake_discord.channels[3000]
    frieda = fake_discord.member_of(111, 206)
    first = fake_discord.message(channel, frieda, "first")
    second = fake_discord.message(channel, frieda, "second", reply_to=first)
    third = fake_discord.message(channel, frieda, "third", reply_to=second)
    channel.raise_on["fetch_message"] = not_found()
    assert await context.gather_context(third) == [first, second]


@finding("BH-ST-8", raises=AssertionError)
async def test_ask_channel_history_needs_the_askers_read_permission(flow_bot, fake_discord, fake_model):
    """/translate checks View Channel + Read Message History for the current channel; /ask does not."""
    channel = fake_discord.channels[3000]
    fake_discord.message(channel, fake_discord.member_of(111, 206), "a secret from before Ana joined")
    ana = fake_discord.member_of(111, 201)  # on the /ask allow-list in the standard world
    blind = discord.Permissions(view_channel=True, send_messages=True, read_message_history=False)
    fake_model.reply("ok")
    await fake_discord.command("ask", fake_discord.interaction(ana, channel, permissions=blind), prompt="summarise", channel_history=5)
    assert fake_model.requests and "a secret" not in fake_model.requests[-1].system


# -- stores: expiry and per-guild state ----------------------------------------------------------------------------------

def test_an_expired_mute_is_gone_on_read_and_the_file_follows(data_dir):
    store = MuteStore()
    store.mute(111, 5, 60)
    store.mutes[111][5] = time.time() - 1
    assert store.is_muted(111, 5) is False
    assert "5" not in json.loads((data_dir / "translate_mute.json").read_text(encoding="utf-8"))["111"]


def test_a_mute_in_one_guild_does_not_touch_another(data_dir):
    store = MuteStore()
    store.mute(111, 5, None)
    assert store.is_muted(222, 5) is False and store.active(222) == []


@finding("BH-ST-16", raises=AssertionError)
def test_unmuting_a_user_whose_mute_already_ran_out_says_they_were_not_muted(data_dir):
    store = MuteStore()
    store.mute(111, 5, 60)
    store.mutes[111][5] = time.time() - 1  # expired, not yet read
    assert store.unmute(111, 5) is False


async def test_a_huge_mute_duration_is_handled(flow_bot, fake_discord):
    """`/autotranslate mute duration:<400 digits>d` is refused by the parser (decisions.md W1), not stored."""
    admin = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("autotranslate mute", admin, user=fake_discord.member_of(111, 206), duration="9" * 400 + "d")
    assert admin.last.content.startswith("❌ Duration must be between")
    assert not flow_bot.mute.is_muted(111, 206)


@finding("BH-ST-12", raises=AssertionError)
def test_the_glossary_cannot_grow_without_bound(data_dir):
    """Every term goes into the system prompt of every translation call of that server."""
    store = GlossaryStore()
    assert not all(store.add(111, f"{n}-" + "x" * 1000) for n in range(500))


def test_glossary_terms_are_per_guild_and_case_insensitive(data_dir):
    store = GlossaryStore()
    existing = store.terms(111)[0]
    assert store.add(111, existing.upper()) is False and store.add(333, existing) is True
    assert store.remove(222, existing) is False and store.terms(333) == [existing]


def test_auto_translate_thread_override_wins_then_parent_then_server(data_dir):
    store = AutoTranslateStore()
    assert store.is_enabled(111, 9999, 3002) is False  # the parent's override (3002 is off in the standard world)
    store.set_channel(111, 9999, True)
    assert store.is_enabled(111, 9999, 3002) is True
    assert store.is_enabled(555, 1, 2) is True  # an unknown guild defaults to on


def test_stats_of_two_guilds_never_mix(data_dir):
    store = StatsStore()
    store.record_translation(111, "xx-lang")
    store.record_translation(222, "yy-lang")
    assert "yy-lang" not in store.get(111)["by_language"] and "xx-lang" not in store.get(222)["by_language"]


# -- /ask configuration --------------------------------------------------------------------------------------------------

def test_a_users_own_prompt_is_not_applied_to_anyone_else(data_dir, set_constant):
    set_constant("OWNER_USER_ID", 100)
    store = AskConfigStore()
    store.allow(201)
    store.allow(202)
    store.set_access_enabled(True)
    store.grant_system(201)
    store.set_user_system_prompt(201, "Pirate.")
    assert store.effective_system_prompt(201) == ("Pirate.", "own")
    assert store.effective_system_prompt(202) == ("", "default")
    assert store.effective_system_prompt(100) == ("", "default")


def test_switching_access_off_suspends_the_prompt_but_keeps_it(data_dir, set_constant):
    set_constant("OWNER_USER_ID", 100)
    store = AskConfigStore()
    store.allow(201)
    store.set_access_enabled(True)
    store.grant_system(201)
    store.set_user_system_prompt(201, "Pirate.")
    store.set_access_enabled(False)
    assert store.effective_system_prompt(201) == ("", "default")
    store.set_access_enabled(True)
    assert store.effective_system_prompt(201) == ("Pirate.", "own")


def test_removing_a_user_deletes_their_permission_and_prompt_from_the_file(data_dir):
    store = AskConfigStore()
    store.allow(201)
    store.grant_system(201)
    store.set_user_system_prompt(201, "Pirate.")
    store.disallow(201)
    saved = json.loads((data_dir / "ask_config.json").read_text(encoding="utf-8"))
    assert 201 not in saved["allowed_user_ids"] and saved["user_system_prompts"] == {} and saved["system_user_ids"] == []


def test_the_daily_quota_resets_on_a_new_utc_day(data_dir):
    store = AskConfigStore()
    store.usage_day, store.usage_count = "2000-01-01", 99
    assert store.use_daily_quota(1) is True and store.usage_count == 1


def test_a_limit_of_zero_means_unlimited(data_dir):
    store = AskConfigStore()
    assert all(store.use_daily_quota(0) for _ in range(5))


@finding("BH-ST-11", raises=AssertionError)
def test_one_user_cannot_use_up_the_daily_quota_of_everyone_else(data_dir):
    """use_daily_quota(limit) has no user or guild argument: a single counter for the whole bot."""
    store = AskConfigStore()
    store.usage_day, store.usage_count = "", 0
    for _ in range(3):
        store.use_daily_quota(3)  # a greedy user's three calls
    assert store.use_daily_quota(3) is True  # another user's first call
