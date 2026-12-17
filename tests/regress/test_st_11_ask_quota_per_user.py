"""BH-ST-11 / decision D1: the /ask daily quota is per user, the owner may give one user a different limit."""
import json

from translatebot.config import cfg

QUOTA_REPLY = "📵 You've used all {} of your `/ask` calls for today. They reset at midnight UTC."


def dm(fake_discord, user_id):
    return fake_discord.interaction(fake_discord.users[user_id], None)


def saved(data_dir):
    return json.loads((data_dir / "ask_config.json").read_text(encoding="utf-8"))


async def ask(fake_discord, user_id, prompt="hi"):
    return await fake_discord.command("ask", dm(fake_discord, user_id), prompt=prompt)


async def test_one_users_calls_do_not_lock_out_another_user(flow_bot, fake_discord, fake_model):
    cfg.ASK_DAILY_LIMIT = 1
    flow_bot.ask_config.allow(202)
    fake_model.reply("a")
    fake_model.reply("b")
    await ask(fake_discord, 201)
    assert (await ask(fake_discord, 201)).last.content == QUOTA_REPLY.format(1)
    assert (await ask(fake_discord, 202)).last.embed.description == "b"
    assert {k: v for k, v in flow_bot.ask_config.usage_counts.items() if k in (201, 202)} == {201: 1, 202: 1}


async def test_the_owner_counts_like_everyone_else(flow_bot, fake_discord, fake_model):
    cfg.ASK_DAILY_LIMIT = 1
    fake_model.reply("a")
    await ask(fake_discord, 100)
    assert (await ask(fake_discord, 100)).last.content == QUOTA_REPLY.format(1)


async def test_askallow_daily_limit_sets_and_resets_a_users_own_limit(flow_bot, fake_discord, fake_model, data_dir):
    cfg.ASK_DAILY_LIMIT = 1
    owner, ana = dm(fake_discord, 100), fake_discord.users[201]
    reply = await fake_discord.command("askallow", owner, user=ana, daily_limit=2)
    assert f"✅ {ana.mention} may now make 2 `/ask` calls a day." in reply.last.content
    assert saved(data_dir)["daily_limits"] == {"201": 2}
    fake_model.reply("x", times=3)
    await ask(fake_discord, 201)
    assert (await ask(fake_discord, 201)).last.embed.description == "x"  # a second call: her limit is 2
    assert (await ask(fake_discord, 201)).last.content == QUOTA_REPLY.format(2)

    back = await fake_discord.command("askallow", dm(fake_discord, 100), user=ana, daily_limit=0)
    assert f"✅ {ana.mention} is back to the default daily limit (1)." in back.last.content
    assert saved(data_dir)["daily_limits"] == {}


async def test_removing_a_user_drops_their_limit(flow_bot, fake_discord, data_dir):
    ana = fake_discord.users[201]
    await fake_discord.command("askallow", dm(fake_discord, 100), user=ana, daily_limit=5)
    await fake_discord.command("askallow", dm(fake_discord, 100), user=ana, remove=True)
    assert saved(data_dir)["daily_limits"] == {}
