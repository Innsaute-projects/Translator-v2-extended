"""BH-BT-12 / decisions.md W3-10: a reaction does nothing only when the message's current text was already posted
publicly under the same settings. After an edit that was not re-translated (held by the author's cooldown, or no
longer foreign) a reaction translates the new text."""
from fakes.model import echo_translator
from translatebot.config import ON_DEMAND_COOLDOWN

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
ENGLISH = "Good morning, how are you all today? I hope you slept well."


async def _auto_translated(fake_discord, channel):
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    return message


async def test_reaction_after_a_held_edit_translates_the_new_text(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    message = await _auto_translated(fake_discord, channel)
    flow_bot.claim_on_demand(206, ON_DEMAND_COOLDOWN)  # the author's cooldown holds the edit
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert [post.embed.description for post in channel.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_2]


async def test_reaction_after_an_edit_to_english_translates_the_new_text(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    message = await _auto_translated(fake_discord, channel)
    await fake_discord.edit(message, ENGLISH)  # needs no auto-translation: nothing is sent
    await fake_discord.settle()
    assert len(fake_model.requests) == 1
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(fake_model.requests) == 2 and fake_model.requests[1].items[0]["text"] == ENGLISH
