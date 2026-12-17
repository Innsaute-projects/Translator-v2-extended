"""Differential probes for the commands area (task 9, cleanup CM).

Each probe drives the offline fake Discord (tests/fakes) against a freshly built bot and returns what the bot
answered, so baseline and current can be compared command by command. Store saves are captured in memory
(never written to the side's data dir), and nothing here calls the model API or the clock-dependent paths.
"""
import asyncio

import discord

from fakes import FakeDiscord
from diff import sigcompat


def _world(ns):
    """A bot with every command registered, attached to the standard fake world; saves go to a list."""
    bot = ns.build_bot()
    world = FakeDiscord().standard()
    world.attach(bot)
    saved = []
    for name, store in vars(bot).items():
        if callable(getattr(store, "save", None)) and callable(getattr(store, "dump", None)):
            store.save = lambda store=store, name=name: saved.append((name, store.dump())) or True
    return bot, world, saved


def _sent(interaction):
    return [(s.kind, s.content, [e.to_dict() for e in s.embeds], s.ephemeral) for s in interaction.sent]


def _registered(bot, name):
    """True if the slash command "name" or "group sub" is on the bot's tree."""
    parts = name.split()
    command = bot.tree.get_command(parts[0])
    for part in parts[1:]:
        command = command.get_command(part) if isinstance(command, discord.app_commands.Group) else None
    return command is not None


def _script(ns, steps):
    """Run (command, guild_id or None for a DM, user_id, channel_id, options) steps; return replies and saves."""
    bot, world, saved = _world(ns)

    async def run():
        out = []
        for name, guild_id, user_id, channel_id, options in steps:
            if guild_id is None:
                interaction = world.interaction(world.users[user_id], None)
            else:
                interaction = world.interaction(world.member_of(guild_id, user_id), world.channels[channel_id])
            if not _registered(bot, name):  # a command one side of the diff does not have (task 15 regrouped the menu)
                out.append((name, guild_id, user_id, [], "no such command"))
                continue
            options = {key: value(world) if callable(value) else value for key, value in options.items()}
            await world.command(name, interaction, reraise=False, **options)
            out.append((name, guild_id, user_id, _sent(interaction), repr(interaction.error)))
        return out

    return {"replies": asyncio.run(run()), "saved": saved, "revision": bot.revision}


def _member(guild_id, user_id):
    return lambda world: world.member_of(guild_id, user_id)


def _channel(channel_id):
    return lambda world: world.channels[channel_id]


def _glossary(ns):
    return _script(ns, [
        ("glossary add", None, 100, None, {"term": "x"}),
        ("glossary add", 111, 206, 3000, {"term": "x"}),
        ("glossary add", 111, 205, 3000, {"term": "   "}),
        ("glossary add", 111, 205, 3000, {"term": " Excalibur "}),
        ("glossary add", 111, 205, 3000, {"term": "Excalibur"}),
        ("glossary remove", 111, 205, 3000, {"term": "Excalibur"}),
        ("glossary remove", 111, 205, 3000, {"term": "nothing"}),
        ("glossary remove", 111, 206, 3000, {"term": "Kirito"}),
        ("glossary list", 111, 206, 3000, {}),
        ("glossary list", 333, 206, 5000, {}),
        ("glossary list", None, 100, None, {}),
        ("stats", 111, 206, 3000, {}),
        ("stats", 333, 206, 5000, {}),
    ])


def _moderation(ns):
    return _script(ns, [
        ("autotranslate server", 111, 206, 3000, {"enabled": "on"}),
        ("autotranslate server", 111, 205, 3000, {"enabled": "off"}),
        ("autotranslate channel", 111, 205, 3000, {"enabled": "on", "channel": _channel(3002)}),
        ("autotranslate channel", 111, 205, 3001, {"enabled": "off"}),
        ("autotranslate mute", 111, 205, 3000, {"user": _member(111, 206), "duration": "abc"}),
        ("autotranslate mute", 111, 205, 3000, {"user": _member(111, 202)}),
        ("autotranslate unmute", 111, 205, 3000, {"user": _member(111, 202)}),
        ("autotranslate unmute", 111, 205, 3000, {"user": _member(111, 206)}),
        ("autotranslate list", 111, 205, 3000, {}),
        ("autotranslate list", 111, 206, 3000, {}),
        ("autotranslate list", None, 100, None, {}),
    ])


def _admin(ns):
    probe_bot = ns.build_bot()
    show, change = sigcompat.config_command(probe_bot, "show"), sigcompat.config_command(probe_bot, "set")
    return _script(ns, [
        ("status", 111, 206, 3000, {}),
        ("status", 333, 206, 5000, {}),
        ("status", None, 100, None, {}),
        ("password", 333, 206, 5000, {"password": "test-password"}),
        ("password", None, 100, None, {"password": "test-password"}),
        ("password", 333, 100, 5000, {"password": "wrong"}),
        ("password", 333, 100, 5000, {"password": "test-password"}),
        (show, 333, 205, 5000, {"key": "TARGET_LANGUAGE"}),
        (show, 111, 206, 3000, {"key": "TARGET_LANGUAGE"}),
        (show, 111, 205, 3000, {"key": "TARGET_LANGUAGE"}),
        (change, 111, 205, 3000, {"key": "MIN_TEXT_LENGTH", "value": "abc"}),
    ])


def _apikey_ask(ns):
    return _script(ns, [
        ("apikey list", 111, 206, 3000, {}),
        ("apikey list", 111, 100, 3000, {}),
        ("apikey add", 111, 100, 3000, {"url": "ftp://x", "model": "m"}),
        ("apikey remove", 111, 100, 3000, {"name": "nope"}),
        ("askallow", 111, 206, 3000, {"user": lambda world: world.users[206]}),
        ("askaccess", 111, 100, 3000, {}),
        ("asksystem", 111, 100, 3000, {}),
        ("askreset", 111, 206, 3000, {}),
        ("askreset", 111, 100, 3000, {}),
    ])


def _helpers(ns):
    """is_admin/is_owner/_can_read/_on_demand_note and _readable_channel on the standard world."""
    world = FakeDiscord().standard()
    owner, mod, plain = world.member_of(111, 100), world.member_of(111, 205), world.member_of(111, 206)
    general = world.channels[3000]
    general.overrides[206] = discord.Permissions.none()
    interactions = [world.interaction(user, channel) for user in (owner, mod, plain) for channel in (general, None)]
    perms = [discord.Permissions(view_channel=v, read_message_history=r) for v in (False, True) for r in (False, True)]

    async def readable():
        out = []
        for user in (owner, mod, plain):
            interaction = world.interaction(user, world.channels[3001])
            for channel_id in (None, 3001, 3000, 3002, 3100, 4000, 999999):
                channel = await ns("_readable_channel")(interaction, channel_id)
                out.append((user.id, channel_id, getattr(channel, "id", None)))
        return out

    return {
        "is_owner": [ns("is_owner")(i) for i in interactions],
        "is_admin": [ns("is_admin")(i) for i in interactions],
        "_can_read": [ns("_can_read")(p) for p in perms],
        "_on_demand_note": sigcompat.on_demand_note(ns),
        "_readable_channel": asyncio.run(readable()),
    }


PROBES = {
    "translatebot/commands/glossary.py:register[pin-cm]": _glossary,
    "translatebot/commands/moderation.py:register[pin-cm]": _moderation,
    "translatebot/commands/admin.py:register[pin-cm]": _admin,
    "translatebot/commands/apikey.py+ask.py:register[pin-cm]": _apikey_ask,
    "translatebot/commands/helpers.py:[pin-cm]/*": _helpers,
}
