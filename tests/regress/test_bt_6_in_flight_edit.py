"""BH-BT-6: an edit translated while a newer edit already waits is not posted; only the latest text is."""
from fakes.model import echo_translator

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."


async def test_in_flight_edit_is_not_posted_when_a_newer_edit_waits(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    for key in flow_bot.keys.keys[1:]:  # one key: the newer edit waits in the queue while the older one is sent
        key.disabled_reason = "HTTP 401"
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    fake_model.translations("EN: " + GERMAN_2, delay=0.5)
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.until(lambda: fake_model.in_flight == 1)
    flow_bot.on_demand_cooldowns.clear()  # not held by the author's edit cooldown
    await fake_discord.edit(message, GERMAN_3)
    await fake_discord.settle()
    assert [post.embed.description for post in channel.sent[1:]] == ["EN: " + GERMAN_3]
