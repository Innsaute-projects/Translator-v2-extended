"""Collect the current contract values that other systems rely on (orchestrator-owned).

kind "command": what Discord receives for each slash command / context menu (scenario "*", item = its name).
kind "prompt":  model-facing prompt text (scenario = rendering case, item = constant name or "render_prompt").
kind "store":   the JSON each store writes after loading fixtures/data (scenario "*", item = file name).
Regenerate the frozen copy only with scripts/update-snapshots.sh (orchestrator, after an approved change).
"""
import json


def _plain(value):
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def collect(make_bot) -> dict:
    from translatebot import prompts
    from translatebot.stores import guild, guild_config, usage
    from translatebot.api.keys import ApiKeyStore

    bot = make_bot()
    commands = {c.name: _plain(c.to_dict(bot.tree)) for c in bot.tree.get_commands()}

    prompt_values = {}
    for name in ("BATCH_PROMPT", "SINGLE_PROMPT", "PERSONALITY_SETTING", "GLOSSARY_SETTING", "DEFAULT_ASK_SYSTEM_PROMPT"):
        prompt_values[f"constant|{name}"] = getattr(prompts, name)
    cases = [
        ("batch-en-plain", "BATCH_PROMPT", "en", None, "", 5),
        ("batch-en-glossary", "BATCH_PROMPT", "en", ["Kirito", "GG"], "", 5),
        ("single-ja-glossary-personality", "SINGLE_PROMPT", "ja", ["Nakama"], "pirate", 5),
        ("batch-en-nocontext", "BATCH_PROMPT", "en", None, "", 0),
    ]
    for scenario, template, language, glossary, personality, max_context in cases:
        prompt_values[f"{scenario}|render_prompt"] = prompts.render_prompt(
            getattr(prompts, template), language, glossary, personality, max_context)

    stores = {}
    for cls in (guild.GuildAuthStore, guild.AutoTranslateStore, guild.MuteStore, guild.GlossaryStore,
                guild.PostLockStore,
                usage.StatsStore, usage.CommandSyncStore, usage.AskConfigStore, ApiKeyStore,
                guild_config.GuildConfigStore):
        stores[cls.filename] = _plain(cls().dump())

    return {"command": {f"*|{k}": v for k, v in commands.items()},
            "prompt": prompt_values,
            "store": {f"*|{k}": v for k, v in stores.items()}}
