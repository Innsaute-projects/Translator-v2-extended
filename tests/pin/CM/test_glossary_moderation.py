"""Characterization (pin) tests for commands/glossary.py and commands/moderation.py: what the code does now, odd results included."""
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
    ("glossaryadd", lambda fd: {"term": "Excalibur"}, "do this"),
    ("glossaryremove", lambda fd: {"term": "Kirito"}, "do this"),
    ("glossarylist", lambda fd: {}, None),
    ("stats", lambda fd: {}, None),
    ("autotranslate", lambda fd: {"enabled": "off"}, "change auto-translate settings"),
    ("translatemute", lambda fd: {"user": fd.member_of(111, 206), "duration": "2h"}, "do this"),
    ("translatelock", lambda fd: {"user": fd.member_of(111, 206)}, "do this"),
    ("translateunmute", lambda fd: {"user": fd.member_of(111, 203)}, "do this"),
    ("notme", lambda fd: {}, None),
    ("notmelist", lambda fd: {}, "do this"),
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


# --- /glossaryadd, /glossaryremove, /glossarylist ---

async def test_glossaryadd_blank_term_is_rejected_without_a_bump(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryadd", ia, term="   ")
    assert (ia.last.kind, ia.last.content, ia.last.ephemeral) == ("response", "❌ Empty term.", True)
    assert _state(flow_bot, data_dir) == before


async def test_glossaryadd_new_term_persists_and_bumps_revision(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryadd", ia, term="  Excalibur ")
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Added `Excalibur` to the glossary.", True)
    assert flow_bot.revision == revision + 1
    assert _json(data_dir, "glossary.json") == {"111": ["Kirito", "GG", "Excalibur"], "222": ["Nakama"]}


async def test_glossaryadd_duplicate_is_case_blind_and_does_not_bump(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryadd", ia, term="kirito")
    assert (ia.last.content, ia.last.ephemeral) == ("`kirito` is already in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossaryremove_present_term_bumps_revision(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryremove", ia, term="  kirito ")
    # pinned as-is: the reply echoes the typed spelling ("kirito"), not the stored one ("Kirito")
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Removed `kirito` from the glossary.", True)
    assert flow_bot.revision == revision + 1
    assert _json(data_dir, "glossary.json") == {"111": ["GG"], "222": ["Nakama"]}


async def test_glossaryremove_absent_term_does_not_bump(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryremove", ia, term="Nakama")  # in guild 222 only
    assert (ia.last.content, ia.last.ephemeral) == ("`Nakama` wasn't in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossaryremove_blank_term_is_not_rejected(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("glossaryremove", ia, term="   ")
    # pinned as-is: unlike /glossaryadd, a blank term gets no "Empty term" reply; the message shows two backticks
    assert (ia.last.content, ia.last.ephemeral) == ("`` wasn't in the glossary.", True)
    assert flow_bot.revision == revision
    assert _state(flow_bot, data_dir) == before


async def test_glossarylist_shows_guild_terms(flow_bot, fake_discord):
    ia = _ia(fake_discord, 206)
    await fake_discord.command("glossarylist", ia)
    assert (ia.last.kind, ia.last.content, ia.last.ephemeral) == ("response", "**Glossary:**\n• Kirito\n• GG", True)


@pytest.mark.parametrize(("guild_id", "channel_id", "expected"), [
    (333, 5000, "The glossary is empty."),  # guild 333 is not activated; the glossary still answers
    (222, 4000, "**Glossary:**\n• Nakama"),
])
async def test_glossarylist_for_a_plain_member_in_other_guilds(flow_bot, fake_discord, guild_id, channel_id, expected):
    ia = _ia(fake_discord, 206, channel_id=channel_id, guild_id=guild_id)
    await fake_discord.command("glossarylist", ia)
    assert (ia.last.content, ia.last.ephemeral) == (expected, True)


# --- /stats ---

STATS_111 = {
    "type": "rich",
    "title": "Translation stats",
    "color": BLURPLE,
    "fields": [
        {"name": "Total translated", "value": "12", "inline": False},
        {"name": "Top source languages", "value": "`ja` — 7\n`fr` — 5", "inline": False},
        {"name": "API calls", "value": "4", "inline": True},
        {"name": "Cache hits", "value": "2", "inline": True},
        # pinned as-is: the cache is bot-wide, so every guild shows the same cache line
        {"name": "Cache size", "value": "0/20000 entries\n0/20000000 chars", "inline": True},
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
            {"name": "API calls", "value": "0", "inline": True},
            {"name": "Cache hits", "value": "0", "inline": True},
            {"name": "Cache size", "value": "0/20000 entries\n0/20000000 chars", "inline": True},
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


# --- /autotranslate ---

async def test_autotranslate_server_wide_off(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate", ia, enabled="off")
    assert (ia.last.content, ia.last.ephemeral) == (
        "✅ Auto-translation is now **OFF** server-wide.\n-# Per-channel overrides (if any) still apply.", True)
    assert _json(data_dir, "auto_translate.json") == {
        "111": {"enabled": False, "channels": {"3001": True, "3002": False}},
        "222": {"enabled": False, "channels": {"4001": True}},
    }


async def test_autotranslate_server_wide_on_in_guild_222(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("autotranslate", ia, enabled="on")
    assert ia.last.content == "✅ Auto-translation is now **ON** server-wide.\n-# Per-channel overrides (if any) still apply."
    assert _json(data_dir, "auto_translate.json")["222"] == {"enabled": True, "channels": {"4001": True}}


async def test_autotranslate_channel_on_and_thread_off(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate", ia, enabled="on", channel=fake_discord.channels[3002])
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Auto-translation is now **ON** in <#3002>.", True)
    thread = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate", thread, enabled="off", channel=fake_discord.channels[3100])
    assert thread.last.content == "✅ Auto-translation is now **OFF** in <#3100>."
    channels = _json(data_dir, "auto_translate.json")["111"]
    assert channels == {"enabled": True, "channels": {"3001": True, "3002": True, "3100": False}}


# --- /translatemute ---

async def test_translatemute_invalid_duration_changes_nothing(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 206), duration="abc")
    assert (ia.last.content, ia.last.ephemeral) == ("❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`.", True)
    assert _state(flow_bot, data_dir) == before


async def test_translatemute_two_hours_sets_an_expiry(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    before = time.time()
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 206), duration="2h")
    after = time.time()
    assert (ia.last.content, ia.last.ephemeral) == (
        f"✅ <@206>'s auto-translation is muted for 2h.\n{NOTE}", True)
    mutes = _json(data_dir, "translate_mute.json")
    assert before + 7200 <= mutes["111"]["206"] <= after + 7200
    assert mutes["111"]["203"] is None and mutes["111"]["204"] == 4102444800.0  # the others are untouched


async def test_translatemute_indefinitely(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 206))
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted indefinitely.\n{NOTE}"
    assert _json(data_dir, "translate_mute.json")["111"] == {"203": None, "204": 4102444800.0, "206": None}


async def test_translatemute_note_without_the_emoji(flow_bot, fake_discord):
    cfg.FORCE_TRANSLATE_EMOJI = ""
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 206), duration="2h")
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted for 2h.\n{NOTE_NO_EMOJI}"


async def test_translatemute_zero_length_mute_is_reported_then_dropped(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    before = time.time()
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 206), duration="0s")
    after = time.time()
    # pinned as-is: a "0s" mute is announced as muted, stored with an expiry of now, and is already expired
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted for 0s.\n{NOTE}"
    assert before <= _json(data_dir, "translate_mute.json")["111"]["206"] <= after
    assert flow_bot.mute.is_muted(111, 206) is False


async def test_translatemute_on_a_locked_user_lifts_the_lock(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatemute", ia, user=fake_discord.member_of(111, 202))
    assert ia.last.content == f"✅ <@202>'s auto-translation is muted indefinitely. Their lock was removed.\n{NOTE}"
    assert _json(data_dir, "notme.json")["locked_users"] == {"111": []}
    assert _json(data_dir, "translate_mute.json")["111"]["202"] is None


# --- /translatelock ---

async def test_translatelock_locks_a_plain_member(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatelock", ia, user=fake_discord.member_of(111, 206))
    assert (ia.last.content, ia.last.ephemeral) == (
        "🔒 <@206>'s messages will always be auto-translated; `/notme` won't turn it off.", True)
    assert _json(data_dir, "notme.json") == {"opted_out": {"111": [201], "222": []}, "locked_users": {"111": [202, 206]}}


async def test_translatelock_on_a_muted_user_lifts_the_mute(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatelock", ia, user=fake_discord.member_of(111, 203))
    assert ia.last.content == (
        "🔒 <@203>'s messages will always be auto-translated; `/notme` won't turn it off. Their mute was lifted.")
    assert _json(data_dir, "translate_mute.json")["111"] == {"204": 4102444800.0}
    assert _json(data_dir, "notme.json")["locked_users"] == {"111": [202, 203]}


async def test_translatelock_on_an_opted_out_user_clears_the_opt_out(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatelock", ia, user=fake_discord.member_of(111, 201))
    # pinned as-is: a lock silently clears the user's /notme opt-out; the reply does not mention it
    assert ia.last.content == "🔒 <@201>'s messages will always be auto-translated; `/notme` won't turn it off."
    assert _json(data_dir, "notme.json") == {"opted_out": {"111": [], "222": []}, "locked_users": {"111": [201, 202]}}


async def test_translatelock_on_a_locked_user_unlocks(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translatelock", ia, user=fake_discord.member_of(111, 202))
    assert (ia.last.content, ia.last.ephemeral) == (
        "✅ <@202>'s auto-translation is unlocked. They can use `/notme` again.", True)
    assert _json(data_dir, "notme.json") == {"opted_out": {"111": [201], "222": []}, "locked_users": {"111": []}}


# --- /translateunmute ---

async def test_translateunmute_muted_user(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translateunmute", ia, user=fake_discord.member_of(111, 203))
    assert (ia.last.content, ia.last.ephemeral) == ("✅ <@203>'s auto-translation is unmuted.", True)
    assert _json(data_dir, "translate_mute.json")["111"] == {"204": 4102444800.0}


async def test_translateunmute_user_not_muted_changes_nothing(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("translateunmute", ia, user=fake_discord.member_of(111, 206))
    assert (ia.last.content, ia.last.ephemeral) == ("<@206> was not muted.", True)
    assert _state(flow_bot, data_dir) == before


# --- /notme ---

async def test_notme_refused_while_muted(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 203)
    await fake_discord.command("notme", ia)
    assert (ia.last.content, ia.last.ephemeral) == (
        "❌ A mod has muted your auto-translation. You can't use `/notme` while muted.", True)
    assert _state(flow_bot, data_dir) == before


async def test_notme_refused_while_locked(flow_bot, fake_discord, data_dir):
    before = _state(flow_bot, data_dir)
    ia = _ia(fake_discord, 202)
    await fake_discord.command("notme", ia)
    assert ia.last.content == (
        "❌ A mod has locked auto-translation on for your messages, so `/notme` can't turn it off.")
    assert _state(flow_bot, data_dir) == before


async def test_notme_opts_a_user_out(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 206)
    await fake_discord.command("notme", ia)
    assert (ia.last.content, ia.last.ephemeral) == (f"✅ Your messages will no longer be auto-translated.\n{NOTE}", True)
    assert _json(data_dir, "notme.json")["opted_out"] == {"111": [201, 206], "222": []}


async def test_notme_opts_an_opted_out_user_back_in(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 201)
    await fake_discord.command("notme", ia)
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Auto-translation is back on for your messages.", True)
    assert _json(data_dir, "notme.json")["opted_out"] == {"111": [], "222": []}


# --- /notmelist ---

async def test_notmelist_full_embed_for_guild_111(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("notmelist", ia)
    assert (ia.last.kind, ia.last.ephemeral) == ("response", True)
    assert ia.last.embed.to_dict() == {
        "type": "rich",
        "title": "/notme status",
        "color": BLURPLE,
        "fields": [
            {"name": "Opted out with /notme (1)", "value": "<@201>", "inline": False},
            {"name": "Locked on by a mod (1)", "value": "<@202>", "inline": False},
            {"name": "Muted by a mod (2)", "value": "<@203> (indefinitely)\n<@204> (until <t:4102444800:R>)",
             "inline": False},
        ],
        "flags": 0,
    }


async def test_notmelist_empty_guild_shows_none(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205, channel_id=4000, guild_id=222)
    await fake_discord.command("notmelist", ia)
    assert [(f["name"], f["value"]) for f in ia.last.embed.to_dict()["fields"]] == [
        ("Opted out with /notme (0)", "*(none)*"),
        ("Locked on by a mod (0)", "*(none)*"),
        ("Muted by a mod (0)", "*(none)*"),
    ]


async def test_notmelist_user_who_left_the_server(flow_bot, fake_discord):
    flow_bot.notme.toggle(111, 999)  # 999 is not a member of guild 111
    ia = _ia(fake_discord, 205)
    await fake_discord.command("notmelist", ia)
    assert ia.last.embed.to_dict()["fields"][0] == {
        "name": "Opted out with /notme (2)", "value": "<@201>\n`999` (left server)", "inline": False}


async def test_notmelist_truncates_a_long_list(flow_bot, fake_discord):
    ids = list(range(5000001, 5000061))  # 60 users who left; with 201 that is 61 opted out
    for uid in ids:
        flow_bot.notme.toggle(111, uid)
    ia = _ia(fake_discord, 205)
    await fake_discord.command("notmelist", ia)
    listing = "\n".join(["<@201>"] + [f"`{uid}` (left server)" for uid in ids])
    assert len(listing) > 1000
    # pinned as-is: the cut is by characters, so it can land mid-line (here inside the 42nd id)
    assert ia.last.embed.to_dict()["fields"][0] == {
        "name": "Opted out with /notme (61)", "value": listing[:1000] + "\n…and 61 total", "inline": False}
