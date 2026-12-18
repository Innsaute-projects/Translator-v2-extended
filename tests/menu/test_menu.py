"""Task 15: the regrouped slash-command menu (plan.md "Tasks 15-16"; decisions.md 23, 24, 26).

/translate message|text|range, /autotranslate server|channel|exclude|mute|unmute|list, /glossary add|remove|list; /notme and
/translatelock are gone, and auto-translation no longer reads notme.json.
"""
import json
import re
from pathlib import Path

import pytest

from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
ROOT = Path(__file__).resolve().parents[2]
NOTE = ("-# This only affects auto-translation. Anyone can still translate these messages on demand, "
        "including the 🌐 reaction (which posts publicly).")


def _ia(fake_discord, user_id, channel_id=3000, guild_id=111):
    return fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])


def _json(data_dir, name):
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


# --- the menu itself ---

def _options(command):
    return [(p.name, p.required) for p in command.parameters]


async def test_groups_subcommands_and_options(flow_bot, fake_discord):
    expected = {
        "translate message": [("message", True), ("language", False), ("query", False)],
        "translate text": [("text", True), ("language", False), ("query", False)],
        "translate range": [("from_message", True), ("to_message", True), ("language", False)],
        "autotranslate server": [("enabled", True)],
        "autotranslate channel": [("enabled", True), ("channel", False)],
        "autotranslate exclude": [("excluded", True), ("channel", False)],
        "autotranslate mute": [("user", True), ("duration", False)],
        "autotranslate unmute": [("user", True)],
        "autotranslate list": [],
        "glossary add": [("term", True)],
        "glossary remove": [("term", True)],
        "glossary list": [("page", False)],
    }
    for name, options in expected.items():
        assert _options(fake_discord.find_command(name)) == options, name
    for group in ("translate", "autotranslate", "glossary"):
        subcommands = {c.qualified_name for c in fake_discord.find_command(group).commands}
        assert subcommands == {n for n in expected if n.startswith(group + " ")}, group
    assert fake_discord.find_command("Translate", menu=True) is not None  # the right-click menu stays


@pytest.mark.parametrize("name", ["translateto", "translaterange", "translatemute", "translateunmute", "translatelock",
                                  "notme", "notmelist", "glossaryadd", "glossaryremove", "glossarylist"])
async def test_replaced_commands_are_gone(flow_bot, fake_discord, name):
    with pytest.raises(KeyError):
        fake_discord.find_command(name)


def test_no_reply_text_names_a_removed_command():
    removed = r"/(translateto|translaterange|translatemute|translateunmute|translatelock|notme|notmelist|glossaryadd|glossaryremove|glossarylist)\b"
    hits = [f"{path.relative_to(ROOT)}:{n}" for path in sorted((ROOT / "translatebot").rglob("*.py"))
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if re.search(removed, line)]
    assert hits == []


# --- /translate message (was /translate message: and /translateto) ---

async def test_translate_message_with_language_like_translateto(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Buenos dias a todos", "source_language": "de"})
    channel = fake_discord.channels[3000]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate message", ia, message=str(message.id), language="Spanish")
    assert "into Spanish (es)" in fake_model.requests[0].system  # task 37 (P1): name and code
    assert (ia.last.kind, ia.last.ephemeral) == ("followup", True)
    assert ia.last.embed.author.name == "Frieda  (de → spanish)"
    assert ia.last.embed.description == "Buenos dias a todos"


async def test_translate_message_default_language_and_query(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Good morning", "source_language": "de", "answer": "A greeting."})
    channel = fake_discord.channels[3000]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate message", ia, message=str(message.id), query="is it polite?")
    request = fake_model.requests[0]
    assert request.payload["query"] == "is it polite?" and request.items[0]["text"] == GERMAN
    assert ia.last.embed.author.name == "Frieda  (de → en)"


# --- /translate text (was /translate text:) ---

async def test_translate_text(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Merci", "source_language": "de"})
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate text", ia, text=" Danke ", language="fr")
    assert fake_model.requests[0].payload == {  # task 37 (P5): typed text goes alone
        "server": ia.guild.name, "channel": ia.channel.name, "transcript": [{"id": 0, "text": "Danke"}], "query": ""}
    assert ia.last.embed.author.name == "Translate  (de → fr)"
    assert flow_bot.stats.get(111)["by_language"]["de"] == 1


# --- /translate range (was /translaterange; language is new) ---

def _range(fake_discord, texts):
    channel = fake_discord.channels[3000]
    return [fake_discord.message(channel, fake_discord.member_of(111, (205, 206)[i % 2]), t) for i, t in enumerate(texts)]


async def test_translate_range_default_is_the_server_language(flow_bot, fake_discord, fake_model):
    cfg.TARGET_LANGUAGE = "de"
    fake_model.translations("Hallo", "Welt", source="en")
    messages = _range(fake_discord, ["Hello", "World"])
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate range", ia, from_message=str(messages[0].id), to_message=str(messages[1].id))
    assert ia.last.embed.author.name == "Range: 2 messages → de"
    assert flow_bot.cache.get(messages[0], "de", flow_bot.revision_for(111)).translation == "Hallo"


async def test_translate_range_with_language(flow_bot, fake_discord, fake_model):
    fake_model.translations("Hola", "Mundo", source="de")
    messages = _range(fake_discord, ["Hallo", "Welt"])
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate range", ia, from_message=str(messages[0].id), to_message=str(messages[1].id),
                               language="  Spanish ")
    assert "into Spanish (es)" in fake_model.requests[0].system  # task 37 (P1): name and code
    assert ia.last.embed.author.name == "Range: 2 messages → spanish"
    assert ia.last.embed.description == "**Mod:** Hola\n**Frieda:** Mundo"
    assert flow_bot.cache.get(messages[0], "spanish", flow_bot.revision_for(111)).translation == "Hola"
    assert flow_bot.cache.get(messages[0], "en", flow_bot.revision_for(111)) is None
    assert 206 in flow_bot.range_cooldowns


async def test_translate_range_nothing_to_translate_names_the_chosen_language(flow_bot, fake_discord, fake_model):
    fake_model.translations("Bonjour", source="fr")  # already French: skipped
    messages = _range(fake_discord, ["Bonjour"])
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate range", ia, from_message=str(messages[0].id), to_message=str(messages[0].id),
                               language="fr")
    assert ia.last.content == "Nothing in that range needs translating into `fr`."


async def test_translate_range_bad_language_is_refused_before_the_cooldown(flow_bot, fake_discord, fake_model):
    ia = _ia(fake_discord, 206)
    await fake_discord.command("translate range", ia, from_message="1", to_message="2", language="y" * 31)
    assert [(s.kind, s.content, s.ephemeral) for s in ia.sent] == [
        ("response", "❌ `language` must be 30 characters or fewer.", True)]
    assert flow_bot.range_cooldowns == {} and flow_bot.range_queue_size == 0
    assert fake_model.requests == []


async def test_translate_range_checks_activation_first(flow_bot, fake_discord):
    ia = _ia(fake_discord, 206, channel_id=5000, guild_id=333)
    await fake_discord.command("translate range", ia, from_message="1", to_message="2", language="y" * 31)
    assert ia.last.content == "This server must be activated with `/password` first."


# --- /autotranslate server, channel (was /autotranslate with and without channel:) ---

async def test_autotranslate_server(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate server", ia, enabled="off")
    assert ia.last.content == "✅ Auto-translation is now **OFF** server-wide.\n-# Per-channel overrides (if any) still apply."
    assert _json(data_dir, "auto_translate.json")["111"]["enabled"] is False


async def test_autotranslate_channel_defaults_to_the_current_channel(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205, channel_id=3002)
    await fake_discord.command("autotranslate channel", ia, enabled="on")
    assert (ia.last.content, ia.last.ephemeral) == ("✅ Auto-translation is now **ON** in <#3002>.", True)
    assert _json(data_dir, "auto_translate.json")["111"]["channels"] == {"3001": True, "3002": True}
    thread = _ia(fake_discord, 205, channel_id=3100)
    await fake_discord.command("autotranslate channel", thread, enabled="off")
    assert thread.last.content == "✅ Auto-translation is now **OFF** in <#3100>."
    assert _json(data_dir, "auto_translate.json")["111"]["channels"]["3100"] is False


async def test_autotranslate_channel_named_channel(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate channel", ia, enabled="off", channel=fake_discord.channels[3001])
    assert ia.last.content == "✅ Auto-translation is now **OFF** in <#3001>."
    assert _json(data_dir, "auto_translate.json")["111"]["channels"] == {"3001": False, "3002": False}


async def test_autotranslate_channel_is_mod_only(flow_bot, fake_discord, data_dir):
    before = (data_dir / "auto_translate.json").read_text(encoding="utf-8")
    ia = _ia(fake_discord, 206)
    await fake_discord.command("autotranslate channel", ia, enabled="off")
    assert ia.last.content == "Only the server owner or an administrator can change auto-translate settings."
    assert (data_dir / "auto_translate.json").read_text(encoding="utf-8") == before


# --- /autotranslate mute, unmute, list (were /translatemute, /translateunmute, /notmelist) ---

async def test_autotranslate_mute_then_unmute(flow_bot, fake_discord, data_dir):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration="30m")
    assert ia.last.content == f"✅ <@206>'s auto-translation is muted for 30m.\n{NOTE}"
    assert flow_bot.mute.is_muted(111, 206)
    again = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate unmute", again, user=fake_discord.member_of(111, 206))
    assert again.last.content == "✅ <@206>'s auto-translation is unmuted."
    assert "206" not in _json(data_dir, "translate_mute.json")["111"]


async def test_autotranslate_list_shows_settings_and_mutes(flow_bot, fake_discord):
    ia = _ia(fake_discord, 205)
    await fake_discord.command("autotranslate list", ia)
    assert ia.last.ephemeral is True
    fields = [(f["name"], f["value"]) for f in ia.last.embed.to_dict()["fields"]]
    assert fields == [
        ("Server-wide", "**ON**"),
        ("Channel overrides (2)", "<#3001>: **ON**\n<#3002>: **OFF**"),
        ("Excluded from the translations channel (1)", "<#3003>"),
        ("Muted by a mod (2)", "<@203> (indefinitely)\n<@204> (until <t:4102444800:R>)"),
    ]


async def test_autotranslate_list_is_mod_only(flow_bot, fake_discord):
    ia = _ia(fake_discord, 206)
    await fake_discord.command("autotranslate list", ia)
    assert ia.last.content == "Only the server owner or an administrator can do this."


# --- /glossary add, remove, list (were /glossaryadd, /glossaryremove, /glossarylist) ---

async def test_glossary_add_remove_list(flow_bot, fake_discord, data_dir):
    revision = flow_bot.revision_for(111)
    add = _ia(fake_discord, 205)
    await fake_discord.command("glossary add", add, term=" Excalibur ")
    assert add.last.content == "✅ Added `Excalibur` to the glossary."
    remove = _ia(fake_discord, 205)
    await fake_discord.command("glossary remove", remove, term="gg")
    assert remove.last.content == "✅ Removed `gg` from the glossary."
    assert flow_bot.revision_for(111) == (revision[0], revision[1] + 2)  # the server's part only (contract v2, 3.4)
    assert _json(data_dir, "glossary.json")["111"] == ["Kirito", "Excalibur"]
    listing = _ia(fake_discord, 206)
    await fake_discord.command("glossary list", listing)
    assert (listing.last.content, listing.last.ephemeral) == ("**Glossary:**\n• Kirito\n• Excalibur", True)


# --- /notme removed: auto-translation covers everyone, notme.json is ignored ---

async def test_former_notme_user_is_auto_translated(flow_bot, fake_discord, fake_model, data_dir):
    assert 201 in _json(data_dir, "notme.json")["opted_out"]["111"]  # still opted out on disk
    fake_model.translations("Good morning", source="de")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 201), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    assert [p.embed.description for p in channel.sent] == ["Good morning"]


async def test_formerly_locked_user_is_still_auto_translated(flow_bot, fake_discord, fake_model):
    fake_model.translations("Good morning", source="de")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 202), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    assert [p.embed.description for p in channel.sent] == ["Good morning"]


async def test_existing_notme_json_is_ignored_and_left_unchanged(flow_bot, fake_discord, fake_model, data_dir):
    before = (data_dir / "notme.json").read_bytes()
    assert not hasattr(flow_bot, "notme")
    mod = fake_discord.member_of(111, 205)
    for user in (201, 202):  # the users notme.json names, muted and unmuted
        await fake_discord.command("autotranslate mute", fake_discord.interaction(mod, fake_discord.channels[3000]),
                                   user=fake_discord.member_of(111, user))
        await fake_discord.command("autotranslate unmute", fake_discord.interaction(mod, fake_discord.channels[3000]),
                                   user=fake_discord.member_of(111, user))
    await fake_discord.command("autotranslate list", fake_discord.interaction(mod, fake_discord.channels[3000]))
    fake_model.translations("Good morning", source="de")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 201), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    assert (data_dir / "notme.json").read_bytes() == before


async def test_no_notme_json_is_fine_and_none_is_created(make_bot, data_dir):
    (data_dir / "notme.json").unlink()
    make_bot()
    assert not (data_dir / "notme.json").exists()
