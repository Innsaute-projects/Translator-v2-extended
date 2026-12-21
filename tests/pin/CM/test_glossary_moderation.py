"""Characterization (pin) tests for commands/glossary.py and commands/moderation.py: what the code does now, odd results included.

Task 15 (decisions.md 23, 24, 26) regrouped the commands: /glossary add|remove|list and
/autotranslate server|channel|mute|unmute|list; /notme and /translatelock are gone, /notmelist became /autotranslate list."""
import json
import time

import pytest

from translatebot.config import cfg

NOTE = ("-# This only affects auto-translation. Anyone can still translate these messages on demand, "
        "including the 🌐 reaction (which posts publicly).")
NOTE_NO_EMOJI = "-# This only affects auto-translation. Anyone can still translate these messages on demand."
MOD_DENIAL = "Only the server owner or an administrator can {}."
DM_DENIAL = "This command can only be used in a server."
BLURPLE = 5793266  # discord.Color.blurple() as Embed.to_dict() stores it


def _ia(fake_discord, user_id, channel_id=3000, guild_id=111):
    """A fresh interaction (a second response on the same interaction raises, so every command gets its own)."""
    return fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])


def _state(flow_bot, data_dir):
    """The config revision and every store file: what a denied or no-op command must leave alone."""
    return flow_bot.revision, {p.name: p.read_text(encoding="utf-8") for p in sorted(data_dir.glob("*.json"))}


def _json(data_dir, name):
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


# --- denials: DM, and plain members for the mod-only commands ---

DENIALS = [
    # (command, options, action in the mod denial; None = open to everyone)
    ("glossary add", lambda fd: {"term": "Excalibur"}, "do this"),
    ("glossary remove", lambda fd: {"term": "Kirito"}, "do this"),
    ("glossary list", lambda fd: {}, None),
    ("stats", lambda fd: {}, None),
    ("autotranslate server", lambda fd: {"enabled": "off"}, "change auto-translate settings"),
    ("autotranslate channel", lambda fd: {"enabled": "off"}, "change auto-translate settings"),
    ("autotranslate mute", lambda fd: {"user": fd.member_of(111, 206), "duration": "2h"}, "do this"),
    ("autotranslate unmute", lambda fd: {"user": fd.member_of(111, 203)}, "do this"),
    ("autotranslate list", lambda fd: {}, "do this"),
]


@pytest.mark.parametrize(("name", "options", "action"), DENIALS, ids=[d[0] for d in DENIALS])
async def test_denials_answer_and_change_no_store(flow_bot, fake_discord, data_dir, name, options, action):
    before = _state(flow_bot, data_dir)
    dm = await fake_discord.command(name, fake_discord.interaction(fake_discord.users[100], None), **options(fake_discord))
    assert (dm.last.content, dm.last.ephemeral) == (DM_DENIAL, True)
    assert _state(flow_bot, data_dir) == before
    if action is None:
        return
    member = await fake_discord.command(name, _ia(fake_discord, 206), **options(fake_discord))
    assert (member.last.content, member.last.ephemeral) == (MOD_DENIAL.format(action), True)
    assert _state(flow_bot, data_dir) == before


# --- /glossary add, remove, list ---

async def test_glossary_add_blank_term_is_rejected_without_a_bump(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary add", ia, term="   ")
    assert (ia.last.kind, ia.last.content, ia.last.ephemeral) == ("response", "❌ Empty term.", True)
    assert _state(flow_bot, data_dir) == before


async def test_glossary_add_new_term_persists_and_bumps_revision(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision_for(111)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary add", ia, term="  Excalibur ")
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Added `Excalibur` to the glossary.", True)
    assert flow_bot.revision_for(111) == (revision[0], revision[1] + 1)  # the server's part only (contract v2, 3.4)
    assert _json(data_dir, "glossary.json") == {"111": ["Kirito", "GG", "Excalibur"], "222": ["Nakama"]}


async def test_glossary_add_duplicate_is_case_blind_and_does_not_bump(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary add", ia, term="kirito")
    assert (ia.last.content, ia.last.ephemeral) == ("`kirito` is already in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossary_remove_present_term_bumps_revision(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision_for(111)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary remove", ia, term="  kirito ")
    # pinned as-is: the reply echoes the typed spelling ("kirito"), not the stored one ("Kirito")
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Removed `kirito` from the glossary.", True)
    assert flow_bot.revision_for(111) == (revision[0], revision[1] + 1)  # the server's part only (contract v2, 3.4)
    assert _json(data_dir, "glossary.json") == {"111": ["GG"], "222": ["Nakama"]}


async def test_glossary_remove_absent_term_does_not_bump(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary remove", ia, term="Nakama")  # in guild 222 only
    assert (ia.last.content, ia.last.ephemeral) == ("`Nakama` wasn't in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossary_remove_blank_term_is_not_rejected(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossary remove", ia, term="   ")
    # pinned as-is: unlike /glossary add, a blank term gets no "Empty term" reply; the message shows two backticks
    assert (ia.last.content, ia.last.ephemeral) == ("`` wasn't in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossary_list_shows_guild_terms(flow_bot, fake_discord):
    ia = _ia(fake_discord, 206)
    await fake_discord.command("glossary list", ia)
    assert (ia.last.kind, ia.last.content, ia.last.ephemeral) == ("response", "**Glossary:**\n• Kirito\n• GG", True)


@pytest.mark.parametrize(("guild_id", "channel_id", "expected"), [
    (333, 5000, "The glossary is empty."),  # guild 333 is not activated; the glossary still answers
    (222, 4000, "**Glossary:**\n• Nakama"),
])
async def test_glossary_list_for_a_plain_member_in_other_guilds(flow_bot, fake_discord, guild_id, channel_id, expected):
    ia = _ia(fake_discord, 206, channel_id=channel_id, guild_id=guild_id)
    await fake_discord.command("glossary list", ia)
    assert (ia.last.content, ia.last.ephemeral) == (expected, True)


# --- /stats ---

STATS_111 = {
    "type": "rich",
    "title": "Translation stats",
    "color": BLURPLE,
    "fields": [
        {"name": "Total translated", "value": "12", "inline": False},
        {"name": "Top source languages", "value": "`ja` — 7\n`fr` — 5", "inline": False},
        {"name": "API calls", "value": "4\n0 today", "inline": True},
        {"name": "Nothing to translate", "value": "0", "inline": True},
        {"name": "Cache hits", "value": "2", "inline": True},
        # pinned as-is: the cache is bot-wide, so every guild shows the same cache line
        {"name": "Cache size", "value": "0/20000 entries\n0/8000000 chars", "inline": True},
    ],
    "footer": {"text": "Tracking since 2026-11-01T00:00:00+00:00"},
    "flags": 0,
}


async def test_stats_full_embed_for_guild_111_is_public(flow_bot, fake_discord):
    channel = fake_discord.channels[3000]
    ia = _ia(fake_discord, 206)
    await fake_discord.command("stats", ia)
    reply = ia.last
    assert (reply.kind, reply.ephemeral) == ("response", False)
    assert reply.message in channel.messages  # a public answer is also a channel message
    assert reply.embed.to_dict() == STATS_111


async def test_stats_with_no_data_omits_languages_and_footer(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("stats", ia)
    assert ia.last.embed.to_dict() == {
        "type": "rich",
        "title": "Translation stats",
        "color": BLURPLE,
        "fields": [
            {"name": "Total translated", "value": "0", "inline": False},  # no "Top source languages" field
            {"name": "API calls", "value": "0\n0 today", "inline": True},
            {"name": "Nothing to translate", "value": "0", "inline": True},
            {"name": "Cache hits", "value": "0", "inline": True},
            {"name": "Cache size", "value": "0/20000 entries\n0/8000000 chars", "inline": True},
        ],
        # no footer: "since" is None
        "flags": 0,
    }


async def test_stats_top_five_languages_by_count(flow_bot, fake_discord):
    flow_bot.stats.guilds[222] = {
        "total": 27, "by_language": {"de": 4, "en": 9, "fr": 3, "ja": 5, "es": 2, "it": 7},
        "since": "2026-12-01T00:00:00+00:00", "api_calls": 6, "cache_hits": 1,
    }
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("stats", ia)
    fields = {f["name"]: f["value"] for f in ia.last.embed.to_dict()["fields"]}
    assert fields["Top source languages"] == "`en` — 9\n`it` — 7\n`ja` — 5\n`de` — 4\n`fr` — 3"  # es (2) is dropped


# --- /autotranslate server, /autotranslate channel ---

async def test_autotranslate_server_wide_off(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate server", ia, enabled="off")
    assert (ia.last.content, ia.last.ephemeral) == (
        "✅ Auto-translation is now **OFF** server-wide.\n-# Per-channel overrides (if any) still apply.", True)
    assert _json(data_dir, "auto_translate.json") == {
        "111": {"enabled": False, "channels": {"3001": True, "3002": False}, "excluded": [3003]},
        "222": {"enabled": False, "channels": {"4001": True}, "excluded": []},
    }


async def test_autotranslate_server_wide_on_in_guild_222(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("autotranslate server", ia, enabled="on")
    assert ia.last.content == "✅ Auto-translation is now **ON** server-wide.\n-# Per-channel overrides (if any) still apply."
    assert _json(data_dir, "auto_translate.json")["222"] == {"enabled": True, "channels": {"4001": True}, "excluded": []}


async def test_autotranslate_channel_on_and_thread_off(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate channel", ia, enabled="on", channel=fake_discord.channels[3002])
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Auto-translation is now **ON** in <#3002>.", True)
    thread = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate channel", thread, enabled="off", channel=fake_discord.channels[3100])
    assert thread.last.content == "✅ Auto-translation is now **OFF** in <#3100>."
    channels = _json(data_dir, "auto_translate.json")["111"]
    assert channels == {"enabled": True, "channels": {"3001": True, "3002": True, "3100": False}, "excluded": [3003]}


# --- /autotranslate mute ---

async def test_autotranslate_mute_invalid_duration_changes_nothing(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration="abc")
    assert (ia.last.content, ia.last.ephemeral) == ("❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`.", True)
    assert _state(flow_bot, data_dir) == before


async def test_autotranslate_mute_two_hours_sets_an_expiry(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    before = time.time()
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration="2h")
    after = time.time()
    assert (ia.last.content, ia.last.ephemeral) == (
        f"✅ <@206>'s auto-translation is muted for 2h.\n{NOTE}", True)
    mutes = _json(data_dir, "translate_mute.json")
    assert before + 7200 <= mutes["111"]["206"] <= after + 7200
    assert mutes["111"]["203"] is None and mutes["111"]["204"] == 4102444800.0  # the others are untouched


async def test_autotranslate_mute_indefinitely(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206))
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted indefinitely.\n{NOTE}"
    assert _json(data_dir, "translate_mute.json")["111"] == {"203": None, "204": 4102444800.0, "206": None}


async def test_autotranslate_mute_note_without_the_emoji(flow_bot, fake_discord):
    cfg.FORCE_TRANSLATE_EMOJI = ""
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration="2h")
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted for 2h.\n{NOTE_NO_EMOJI}"


@pytest.mark.parametrize("duration", ["0s", "0m", "366d", "9" * 400 + "d", "9" * 5000 + "d"])
async def test_autotranslate_mute_out_of_range_duration_is_refused(flow_bot, fake_discord, data_dir, duration):
    # decisions.md W1: more than 0 and at most 365d
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration=duration)
    assert (ia.last.content, ia.last.ephemeral) == (
        "❌ Duration must be between 1s and 365d. Leave it empty to mute indefinitely.", True)
    assert not flow_bot.mute.is_muted(111, 206)


async def test_autotranslate_mute_leaves_notme_json_alone(flow_bot, fake_discord, data_dir):
    # task 15 (decisions.md 26): /translatemute used to lift a /translatelock lock; with the lock gone, muting a
    # formerly locked user says nothing about locks and notme.json is no longer written
    notme_before = (data_dir / "notme.json").read_text(encoding="utf-8")
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 202))
    assert ia.last.content == f"✅ <@202>'s auto-translation is muted indefinitely.\n{NOTE}"
    assert (data_dir / "notme.json").read_text(encoding="utf-8") == notme_before
    assert _json(data_dir, "translate_mute.json")["111"]["202"] is None


# --- /autotranslate unmute ---

async def test_autotranslate_unmute_muted_user(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate unmute", ia, user=fake_discord.member_of(111, 203))
    assert (ia.last.content, ia.last.ephemeral) == ("✅ <@203>'s auto-translation is unmuted.", True)
    assert _json(data_dir, "translate_mute.json")["111"] == {"204": 4102444800.0}


async def test_autotranslate_unmute_user_not_muted_changes_nothing(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate unmute", ia, user=fake_discord.member_of(111, 206))
    assert (ia.last.content, ia.last.ephemeral) == ("<@206> was not muted.", True)
    assert _state(flow_bot, data_dir) == before


# --- /autotranslate list (was /notmelist) ---

async def test_autotranslate_list_full_embed_for_guild_111(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate list", ia)
    assert (ia.last.kind, ia.last.ephemeral) == ("response", True)
    assert ia.last.embed.to_dict() == {
        "type": "rich",
        "title": "Auto-translate status",
        "color": BLURPLE,
        "fields": [
            {"name": "Server-wide", "value": "**ON**", "inline": False},
            {"name": "Channel overrides (2)", "value": "<#3001>: **ON**\n<#3002>: **OFF**", "inline": False},
            {"name": "Excluded from the translations channel (1)", "value": "<#3003>", "inline": False},
            {"name": "Muted by a mod (2)", "value": "<@203> (indefinitely)\n<@204> (until <t:4102444800:R>)",
             "inline": False},
        ],
        "flags": 0,
    }


async def test_autotranslate_list_guild_222_and_a_guild_with_no_settings(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("autotranslate list", ia)
    assert [(f["name"], f["value"]) for f in ia.last.embed.to_dict()["fields"]] == [
        ("Server-wide", "**OFF**"),
        ("Channel overrides (1)", "<#4001>: **ON**"),
        ("Muted by a mod (0)", "*(none)*"),
    ]
    flow_bot.auto_translate.guilds.pop(222)  # no stored entry: the default (on, no overrides) is shown
    again = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("autotranslate list", again)
    assert [(f["name"], f["value"]) for f in again.last.embed.to_dict()["fields"]] == [
        ("Server-wide", "**ON**"),
        ("Channel overrides (0)", "*(none)*"),
        ("Muted by a mod (0)", "*(none)*"),
    ]


async def test_autotranslate_list_user_who_left_the_server(flow_bot, fake_discord):
    flow_bot.mute.mute(111, 999, None)  # 999 is not a member of guild 111
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate list", ia)
    assert ia.last.embed.to_dict()["fields"][3] == {
        "name": "Muted by a mod (3)",
        "value": "<@203> (indefinitely)\n<@204> (until <t:4102444800:R>)\n`999` (left server) (indefinitely)",
        "inline": False}


async def test_autotranslate_list_truncates_a_long_list(flow_bot, fake_discord):
    ids = list(range(5000001, 5000061))  # 60 muted users who left; with 203 and 204 that is 62 muted
    for uid in ids:
        flow_bot.mute.mute(111, uid, None)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate list", ia)
    listing = "\n".join(["<@203> (indefinitely)", "<@204> (until <t:4102444800:R>)"]
                        + [f"`{uid}` (left server) (indefinitely)" for uid in ids])
    assert len(listing) > 1000
    # whole lines, then how many were left out (BH-CM-11)
    lines = listing.split("\n")
    field = ia.last.embed.to_dict()["fields"][3]
    *shown, tail = field["value"].split("\n")
    assert shown == lines[:len(shown)] and len(field["value"]) <= 1000
    assert tail == f"…and {62 - len(shown)} more" and 0 < len(shown) < 62
    assert field["name"] == "Muted by a mod (62)"


async def test_autotranslate_list_truncates_many_channel_overrides(flow_bot, fake_discord):
    for cid in range(6000001, 6000061):
        flow_bot.auto_translate.set_channel(111, cid, False)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate list", ia)
    listing = "\n".join(["<#3001>: **ON**", "<#3002>: **OFF**"] + [f"<#{cid}>: **OFF**" for cid in range(6000001, 6000061)])
    assert len(listing) > 1000
    lines = listing.split("\n")
    field = ia.last.embed.to_dict()["fields"][1]
    *shown, tail = field["value"].split("\n")
    assert shown == lines[:len(shown)] and len(field["value"]) <= 1000
    assert tail == f"…and {62 - len(shown)} more" and 0 < len(shown) < 62
    assert field["name"] == "Channel overrides (62)"
