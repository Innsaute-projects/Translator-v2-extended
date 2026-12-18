"""BH-BT-16: an edit of a translated message that discord.py no longer caches (only on_raw_message_edit fires) is
re-translated; a raw update that leaves the translated text as it was (an embed unfurl) is not."""
from types import SimpleNamespace

from fakes.model import echo_translator

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."


def _raw_edit(message):
    return SimpleNamespace(message_id=message.id, channel_id=message.channel.id, cached_message=None, message=message)


async def test_uncached_edit_is_retranslated(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    await flow_bot.on_raw_message_edit(_raw_edit(message))  # same text: nothing to do
    message.content = GERMAN_2
    await flow_bot.on_raw_message_edit(_raw_edit(message))
    await fake_discord.until(lambda: len(channel.sent) == 2)
    await fake_discord.settle()
    assert [post.embed.description for post in channel.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_2]
    assert channel.sent[1].embed.author.name.startswith("✏️ ")
