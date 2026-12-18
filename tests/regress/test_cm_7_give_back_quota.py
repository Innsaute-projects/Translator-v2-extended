"""BH-CM-7 (W2-7): a reserved /ask call is charged once the model answered and given back otherwise (a failure, an
error before the answer), on the day it was reserved only."""
from translatebot.stores.usage import AskConfigStore


def test_give_back_only_on_the_reservation_day(data_dir):
    store = AskConfigStore()
    assert store.use_daily_quota(206, 5) and store.use_daily_quota(206, 5)
    day = store.usage_day
    store.give_back_daily_quota(206, day)
    assert store.usage_counts == {206: 1}
    store.usage_day = "2000-01-01"  # the counters were reset for a new day meanwhile
    store.give_back_daily_quota(206, day)
    assert store.usage_counts == {206: 1}


async def test_an_error_before_the_answer_gives_the_call_back(flow_bot, fake_discord, fake_model, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("history unavailable")
    monkeypatch.setattr("translatebot.commands.ask.gather_channel_history", broken)
    flow_bot.ask_config.use_daily_quota(100, 0)  # start the count for today
    used = flow_bot.ask_config.usage_counts[100]
    interaction = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    await fake_discord.command("ask", interaction, reraise=False, prompt="hello")
    assert isinstance(interaction.error, RuntimeError) and fake_model.requests == []
    assert flow_bot.ask_config.usage_counts[100] == used


async def test_a_good_answer_stays_charged_and_stored_when_sending_it_fails(flow_bot, fake_discord, fake_model):
    from fakes import http_error
    fake_model.reply("Paris.")
    flow_bot.ask_config.use_daily_quota(100, 0)
    used = flow_bot.ask_config.usage_counts[100]
    interaction = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    interaction.raise_on["followup.send"] = http_error(500)
    await fake_discord.command("ask", interaction, reraise=False, prompt="capital of France?")
    assert interaction.error is not None
    assert flow_bot.ask_config.usage_counts[100] == used + 1
    assert flow_bot.ask_history[100][-1] == {"role": "assistant", "content": "Paris."}
