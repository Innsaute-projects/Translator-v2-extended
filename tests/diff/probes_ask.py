"""Differential probes for the per-user /ask system prompts (task 16).

Same offline fake Discord as probes_pin_cm: each probe returns what the bot answered and what it saved. On the
baseline the new `system` option and the non-owner /asksystem answers differ, which is what check-scope reports.
"""
import asyncio

from fakes import FakeDiscord


def _script(ns, steps):
    """Run (command, user_id, options) steps as DMs against a fresh bot; return the replies and the saves."""
    bot = ns.build_bot()
    world = FakeDiscord().standard()
    world.attach(bot)
    saved = []
    for name, store in vars(bot).items():
        if callable(getattr(store, "save", None)) and callable(getattr(store, "dump", None)):
            store.save = lambda store=store, name=name: saved.append((name, store.dump())) or True

    async def run():
        out = []
        for name, user_id, options in steps:
            interaction = world.interaction(world.users[user_id], None)
            options = {key: value(world) if callable(value) else value for key, value in options.items()}
            await world.command(name, interaction, reraise=False, **options)
            sent = [(s.kind, s.content, [e.to_dict() for e in s.embeds], s.ephemeral) for s in interaction.sent]
            out.append((name, user_id, sent, repr(interaction.error)))
        return out

    return {"replies": asyncio.run(run()), "saved": saved}


def _asksystem(ns):
    ana = {"user": lambda world: world.users[201]}
    return _script(ns, [
        ("asksystem", 201, {"prompt": "Ana's own."}),
        ("askallow", 100, {**ana, "system": True}),
        ("asksystem", 201, {"prompt": "Ana's own."}),
        ("asksystem", 201, {}),
        ("asksystem", 100, {"prompt": "Owner default."}),
        ("asksystem", 201, {"prompt": "reset"}),
        ("askaccess", 100, {}),
        ("askaccess", 100, {"enabled": False}),
        ("asksystem", 201, {"prompt": "again"}),
        ("askallow", 100, {"user": lambda world: world.users[206], "system": False}),
        ("askallow", 100, {**ana, "system": False}),
        ("askallow", 100, {**ana, "remove": True}),
    ])


PROBES = {
    "translatebot/commands/ask.py:register[ask]": _asksystem,
}
