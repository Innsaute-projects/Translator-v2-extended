"""Per-user /ask system prompts (task 16; decisions.md 25 and 28)."""
import json

from translatebot.prompts import DEFAULT_ASK_SYSTEM_PROMPT

DEFAULT = DEFAULT_ASK_SYSTEM_PROMPT.strip()
OWNER, ANA, STRANGER = 100, 201, 206
DENIED_SYSTEM = "You're not allowed to use this command. Ask the bot owner to allow you with `/askallow` and `system:true`."
DENIED_OVERRIDE = "❌ Only the bot owner and users allowed to set a system prompt can use `system_override`."


def dm(fake_discord, user_id):
    return fake_discord.interaction(fake_discord.users[user_id], None)


def saved(data_dir):
    return json.loads((data_dir / "ask_config.json").read_text(encoding="utf-8"))


async def run(fake_discord, name, user_id, **options):
    return await fake_discord.command(name, dm(fake_discord, user_id), **options)


async def grant(fake_discord, user_id=ANA):
    return await run(fake_discord, "askallow", OWNER, user=fake_discord.users[user_id], system=True)


async def ask_system(fake_discord, fake_model, user_id, **options):
    """The system prompt the model received for one /ask call by this user."""
    fake_model.reply("ok")
    await run(fake_discord, "ask", user_id, prompt="hi", **options)
    return fake_model.requests[-1].system


# --- the store -------------------------------------------------------------------------------------------------------

def test_an_old_file_without_the_new_keys_loads_unchanged(data_dir):
    from translatebot.stores.usage import AskConfigStore
    old = {"system_prompt": "Be brief.", "allowed_user_ids": [201, 202], "access_enabled": True,
           "usage_day": "2026-12-01", "usage_count": 3}
    (data_dir / "ask_config.json").write_text(json.dumps(old), encoding="utf-8")
    store = AskConfigStore()
    assert (store.system_prompt, store.allowed_user_ids, store.access_enabled) == ("Be brief.", {201, 202}, True)
    assert (store.user_system_prompts, store.system_user_ids) == ({}, set())
    # the old single `usage_count` is dropped; the per-user counters and limits start empty (decisions.md D1)
    assert store.dump() == {"system_prompt": "Be brief.", "allowed_user_ids": [201, 202], "access_enabled": True,
                            "usage_day": "2026-12-01", "usage_counts": {}, "daily_limits": {},
                            "total_counts": {}, "total_since": "",
                            "user_system_prompts": {}, "system_user_ids": []}


def test_the_new_keys_round_trip(data_dir):
    from translatebot.stores.usage import AskConfigStore
    (data_dir / "ask_config.json").write_text(json.dumps({
        "allowed_user_ids": [201], "user_system_prompts": {"201": "Pirate."}, "system_user_ids": [201]}), encoding="utf-8")
    store = AskConfigStore()
    assert store.user_system_prompts == {201: "Pirate."} and store.system_user_ids == {201}
    assert store.dump()["user_system_prompts"] == {"201": "Pirate."}
    assert store.dump()["system_user_ids"] == [201]


# --- effective prompt (decisions.md 31): owner: override > own saved > default; others: override > own > default -----

async def test_each_precedence_step(flow_bot, fake_discord, fake_model):
    await grant(fake_discord)
    assert await ask_system(fake_discord, fake_model, ANA) == DEFAULT  # nothing saved: the built-in default

    await run(fake_discord, "asksystem", OWNER, prompt="Owner's own.")
    assert await ask_system(fake_discord, fake_model, ANA) == DEFAULT  # the owner's prompt is the owner's only
    assert await ask_system(fake_discord, fake_model, OWNER) == "Owner's own."

    await run(fake_discord, "asksystem", ANA, prompt="Ana's own.")
    assert await ask_system(fake_discord, fake_model, ANA) == "Ana's own."
    assert await ask_system(fake_discord, fake_model, OWNER) == "Owner's own."  # the owner is not affected

    assert await ask_system(fake_discord, fake_model, ANA, system_override="One-off.") == "One-off."  # override beats all


async def test_the_owners_prompt_never_reaches_other_users(flow_bot, fake_discord, fake_model):
    await grant(fake_discord)  # Ana: allowed with the permission, but no prompt of her own
    await run(fake_discord, "askallow", OWNER, user=fake_discord.users[203])  # allowed, no permission
    await run(fake_discord, "asksystem", OWNER, prompt="Owner's own.")
    assert await ask_system(fake_discord, fake_model, ANA) == DEFAULT
    assert await ask_system(fake_discord, fake_model, 203) == DEFAULT
    await run(fake_discord, "asksystem", ANA, prompt="Ana's own.")
    assert await ask_system(fake_discord, fake_model, 203) == DEFAULT
    assert await ask_system(fake_discord, fake_model, OWNER) == "Owner's own."


# --- /askallow system / remove ----------------------------------------------------------------------------------------

async def test_askallow_system_true_adds_the_user_and_grants_the_permission(flow_bot, fake_discord, data_dir):
    interaction = await grant(fake_discord, STRANGER)
    assert interaction.last.content == (
        "✅ Added <@206> to the `/ask` allow-list.\n✅ <@206> may now set their own `/ask` system prompt with `/asksystem`.")
    assert saved(data_dir)["allowed_user_ids"] == [201, 206] and saved(data_dir)["system_user_ids"] == [206]

    again = await grant(fake_discord, STRANGER)
    assert again.last.content == (
        "<@206> is already on the `/ask` allow-list.\n<@206> already may set their own `/ask` system prompt.")


async def test_askallow_system_false_revokes_and_deletes_the_prompt(flow_bot, fake_discord, fake_model, data_dir):
    await grant(fake_discord)
    await run(fake_discord, "asksystem", ANA, prompt="Ana's own.")
    assert saved(data_dir)["user_system_prompts"] == {"201": "Ana's own."}

    interaction = await run(fake_discord, "askallow", OWNER, user=fake_discord.users[ANA], system=False)
    assert interaction.last.content == (
        "<@201> is already on the `/ask` allow-list.\n"
        "✅ <@201> may no longer set their own `/ask` system prompt; their prompt was deleted.")
    data = saved(data_dir)
    assert data["allowed_user_ids"] == [201]  # still allowed to use /ask
    assert (data["system_user_ids"], data["user_system_prompts"]) == ([], {})
    assert await ask_system(fake_discord, fake_model, ANA) == DEFAULT

    nothing = await run(fake_discord, "askallow", OWNER, user=fake_discord.users[ANA], system=False)
    assert nothing.last.content == "<@201> is already on the `/ask` allow-list.\n<@201> had no system-prompt permission."


async def test_askallow_system_false_never_adds_a_user(flow_bot, fake_discord, data_dir):
    before = saved(data_dir)
    interaction = await run(fake_discord, "askallow", OWNER, user=fake_discord.users[STRANGER], system=False)
    assert (interaction.last.content, interaction.last.ephemeral) == ("<@206> isn't on the `/ask` allow-list.", True)
    assert saved(data_dir) == before
    assert flow_bot.ask_config.allowed_user_ids == {201} and flow_bot.ask_config.system_user_ids == set()


async def test_askallow_remove_deletes_the_user_their_permission_and_their_prompt(flow_bot, fake_discord, data_dir):
    await grant(fake_discord)
    await run(fake_discord, "asksystem", ANA, prompt="Ana's own.")
    interaction = await run(fake_discord, "askallow", OWNER, user=fake_discord.users[ANA], remove=True)
    assert interaction.last.content == "✅ Removed <@201> from the `/ask` allow-list."
    data = saved(data_dir)
    assert (data["allowed_user_ids"], data["system_user_ids"], data["user_system_prompts"]) == ([], [], {})


async def test_askallow_without_system_leaves_the_permission_alone(flow_bot, fake_discord, data_dir):
    await grant(fake_discord)
    interaction = await run(fake_discord, "askallow", OWNER, user=fake_discord.users[ANA])
    assert interaction.last.content == "<@201> is already on the `/ask` allow-list."
    assert saved(data_dir)["system_user_ids"] == [201]


async def test_askaccess_view_lists_users_with_the_permission(flow_bot, fake_discord):
    await grant(fake_discord)
    interaction = await run(fake_discord, "askaccess", OWNER)
    assert interaction.last.content == (
        "`/ask` access for allowed users is currently **enabled**.\nAllowed users: <@201>\n"
        "May set their own system prompt: <@201>")


# --- /asksystem -------------------------------------------------------------------------------------------------------

async def test_an_allowed_user_without_the_permission_is_refused(flow_bot, fake_discord):
    for options in ({}, {"prompt": "mine"}):
        interaction = await run(fake_discord, "asksystem", ANA, **options)
        assert (interaction.last.content, interaction.last.ephemeral) == (DENIED_SYSTEM, True)
    assert flow_bot.ask_config.user_system_prompts == {}


async def test_access_off_blocks_asksystem_for_everyone_but_the_owner(flow_bot, fake_discord, data_dir):
    await grant(fake_discord)
    await run(fake_discord, "askaccess", OWNER, enabled=False)
    interaction = await run(fake_discord, "asksystem", ANA, prompt="mine")
    assert interaction.last.content == DENIED_SYSTEM
    assert saved(data_dir)["user_system_prompts"] == {}

    owner = await run(fake_discord, "asksystem", OWNER, prompt="Owner's.")  # the owner is never blocked
    assert owner.last.content == "✅ `/ask` system prompt updated."

    await run(fake_discord, "askaccess", OWNER, enabled=True)
    back = await run(fake_discord, "asksystem", ANA, prompt="mine")
    assert back.last.content == "✅ Your `/ask` system prompt updated."


async def test_a_permitted_user_sets_views_and_resets_their_own_prompt(flow_bot, fake_discord, data_dir):
    await grant(fake_discord)
    view = await run(fake_discord, "asksystem", ANA)
    assert view.last.content == (
        "Your current `/ask` system prompt (the built-in default):\n```(default)\n" + DEFAULT_ASK_SYSTEM_PROMPT + "```")

    await run(fake_discord, "asksystem", OWNER, prompt="Owner default.")
    view = await run(fake_discord, "asksystem", ANA)  # the owner's prompt is not hers
    assert view.last.content == (
        "Your current `/ask` system prompt (the built-in default):\n```(default)\n" + DEFAULT_ASK_SYSTEM_PROMPT + "```")

    interaction = await run(fake_discord, "asksystem", ANA, prompt="  Be a pirate.  ")
    assert (interaction.last.content, interaction.last.ephemeral) == ("✅ Your `/ask` system prompt updated.", True)
    assert saved(data_dir)["user_system_prompts"] == {"201": "Be a pirate."}
    assert saved(data_dir)["system_prompt"] == "Owner default."  # the owner's prompt is untouched
    view = await run(fake_discord, "asksystem", ANA)
    assert view.last.content == "Your current `/ask` system prompt (your own prompt):\n```Be a pirate.```"

    reset = await run(fake_discord, "asksystem", ANA, prompt="reset")
    assert reset.last.content == "✅ Your own `/ask` system prompt was cleared; the default applies again."
    assert saved(data_dir)["user_system_prompts"] == {}
    assert saved(data_dir)["system_prompt"] == "Owner default."


async def test_a_permitted_users_prompt_is_refused_over_the_input_limit(flow_bot, fake_discord, data_dir, set_constant):
    await grant(fake_discord)
    set_constant("MAX_INPUT_CHARS", 10)
    interaction = await run(fake_discord, "asksystem", ANA, prompt="x" * 11)
    assert interaction.last.content == "❌ Keep it under 10 characters."
    assert saved(data_dir)["user_system_prompts"] == {}


# --- /ask system_override (decisions.md 28) ---------------------------------------------------------------------------

async def test_system_override_is_refused_for_an_allowed_user_without_the_permission(flow_bot, fake_discord, fake_model, data_dir):
    interaction = await run(fake_discord, "ask", ANA, prompt="hi", system_override="Be a pirate.")
    assert [s.kind for s in interaction.sent] == ["response"]
    assert (interaction.last.content, interaction.last.ephemeral) == (DENIED_OVERRIDE, True)
    assert fake_model.requests == []
    assert saved(data_dir)["usage_counts"] == {"100": 3}  # the refused call used no quota

    fake_model.reply("fine")  # without the override the same user is answered as before
    plain = await run(fake_discord, "ask", ANA, prompt="hi")
    assert plain.last.embed.description == "fine"


async def test_system_override_works_for_the_owner_and_for_a_permitted_user(flow_bot, fake_discord, fake_model):
    await grant(fake_discord)
    assert await ask_system(fake_discord, fake_model, OWNER, system_override="Owner one-off.") == "Owner one-off."
    assert await ask_system(fake_discord, fake_model, ANA, system_override="Ana one-off.") == "Ana one-off."


async def test_system_override_is_refused_for_a_permitted_user_once_access_is_off(flow_bot, fake_discord, fake_model):
    await grant(fake_discord)
    await run(fake_discord, "askaccess", OWNER, enabled=False)
    interaction = await run(fake_discord, "ask", ANA, prompt="hi", system_override="x")
    assert interaction.last.content == "You're not allowed to use this command. Ask the bot owner to add you with `/askallow`."
    assert fake_model.requests == []


# --- stored prompts apply only while the user may set prompts right now ------------------------------------------------

STALE_FILE = {
    "system_prompt": "Owner default.", "allowed_user_ids": [201, 203], "access_enabled": True,
    "usage_day": "2026-12-01", "usage_counts": {"100": 3},
    "user_system_prompts": {"100": "Owner entry.", "201": "Ana's own.", "203": "No permission.", "206": "Not allowed."},
    "system_user_ids": [201],
}


def test_a_prompt_applies_only_to_a_user_who_may_set_prompts_now(data_dir):
    from translatebot.stores.usage import AskConfigStore
    (data_dir / "ask_config.json").write_text(json.dumps(STALE_FILE), encoding="utf-8")
    store = AskConfigStore()
    assert store.effective_system_prompt(201) == ("Ana's own.", "own")
    assert store.effective_system_prompt(203) == ("", "default")  # allowed, but no permission
    assert store.effective_system_prompt(206) == ("", "default")  # not even allowed
    assert store.effective_system_prompt(OWNER) == ("Owner default.", "owner")  # an owner entry is ignored
    assert store.user_system_prompts[203] == "No permission."  # stays in the store ...
    assert json.loads(json.dumps(store.dump()))["user_system_prompts"]["203"] == "No permission."  # ... and on disk

    store.access_enabled = False
    assert store.effective_system_prompt(201) == ("", "default")  # access off: not applied
    assert store.user_system_prompts[201] == "Ana's own."


async def test_ask_ignores_stored_prompts_of_users_without_the_permission(flow_bot, fake_discord, fake_model):
    flow_bot.ask_config.load(STALE_FILE)
    assert await ask_system(fake_discord, fake_model, ANA) == "Ana's own."
    assert await ask_system(fake_discord, fake_model, 203) == DEFAULT
    assert await ask_system(fake_discord, fake_model, OWNER) == "Owner default."

    await run(fake_discord, "askaccess", OWNER, enabled=False)
    flow_bot.ask_config.access_enabled = False
    refused = await run(fake_discord, "ask", ANA, prompt="hi")  # access off: she cannot ask at all
    assert refused.last.content.startswith("You're not allowed")


async def test_the_owners_asksystem_view_ignores_an_owner_entry(flow_bot, fake_discord):
    flow_bot.ask_config.load(STALE_FILE)
    view = await run(fake_discord, "asksystem", OWNER)
    assert view.last.content == "Current `/ask` system prompt:\n```Owner default.```"
    flow_bot.ask_config.system_prompt = ""
    view = await run(fake_discord, "asksystem", OWNER)
    assert view.last.content == "Current `/ask` system prompt:\n```(default)\n" + DEFAULT_ASK_SYSTEM_PROMPT + "```"


# --- disallow saves whenever anything changed ---------------------------------------------------------------------------

def test_disallow_saves_when_only_the_permission_or_prompt_was_left(data_dir):
    from translatebot.stores.usage import AskConfigStore
    left_over = {**STALE_FILE, "allowed_user_ids": [201], "system_user_ids": [201, 206]}
    (data_dir / "ask_config.json").write_text(json.dumps(left_over), encoding="utf-8")
    store = AskConfigStore()
    assert store.disallow(206) is False  # not on the allow-list, as before ...
    data = saved(data_dir)  # ... yet the leftover permission and prompt are gone from disk
    assert data["system_user_ids"] == [201] and "206" not in data["user_system_prompts"]

    assert store.disallow(203) is False  # only a stored prompt was left
    assert "203" not in saved(data_dir)["user_system_prompts"]
    assert store.disallow(201) is True
    assert saved(data_dir)["allowed_user_ids"] == [] and saved(data_dir)["system_user_ids"] == []
