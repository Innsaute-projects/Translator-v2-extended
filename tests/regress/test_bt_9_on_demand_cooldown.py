"""BH-BT-9 (D4): one per-user on-demand cooldown (ON_DEMAND_COOLDOWN) shared by reactions, the Translate menu and
edits, in every server. A reaction inside it is ignored, the menu says how long to wait, and an edit is held and
translated when it ends (only the latest text)."""
from fakes.model import echo_translator
from translatebot.config import ON_DEMAND_COOLDOWN

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."


def test_the_cooldown_is_five_seconds():
    assert ON_DEMAND_COOLDOWN == 5.0


async def test_reactions_and_the_menu_share_one_cooldown_per_user_across_servers(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    off, beta = fake_discord.channels[3002], fake_discord.channels[4001]
    first = fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN)
    second = fake_discord.message(beta, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.react(first, fake_discord.member_of(111, 201))
    await fake_discord.react(second, fake_discord.member_of(222, 201))  # the same user in another server: ignored
    menu = fake_discord.interaction(fake_discord.member_of(222, 201), beta)
    await fake_discord.context_menu("Translate", menu, second)
    assert len(fake_model.requests) == 1 and len(off.sent) == 1 and beta.sent == []
    assert second.id not in flow_bot._reaction_translated
    assert [(s.kind, s.content, s.ephemeral) for s in menu.sent] == [
        ("response", "⏱️ Please wait 5s before using this command again.", True)]
    await fake_discord.react(second, fake_discord.member_of(222, 202))  # another user is not held up
    assert len(beta.sent) == 1


async def test_edits_inside_the_cooldown_are_held_and_only_the_latest_is_translated(flow_bot, fake_discord, fake_model,
                                                                                   set_constant):
    set_constant("ON_DEMAND_COOLDOWN", 0.3)
    fake_model.handler = echo_translator("EN: ")
    alpha, beta = fake_discord.channels[3001], fake_discord.channels[4001]
    a = await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    b = await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.until(lambda: alpha.sent and beta.sent)
    await fake_discord.settle()
    await fake_discord.edit(a, GERMAN_2)  # starts the author's cooldown
    await fake_discord.edit(b, GERMAN_2)  # the same author in another server: held
    await fake_discord.edit(b, GERMAN_3)  # replaces the held text
    assert flow_bot._held_edits[b.id].content == GERMAN_3
    await fake_discord.until(lambda: len(beta.sent) == 2)
    await fake_discord.settle()
    assert [post.embed.description for post in alpha.sent[1:]] == ["EN: " + GERMAN_2]
    assert [post.embed.description for post in beta.sent[1:]] == ["EN: " + GERMAN_3]
    assert [r.payload["messages"][0]["text"] for r in fake_model.requests[2:]] == [GERMAN_2, GERMAN_3]


async def test_a_held_edit_of_a_deleted_message_is_dropped(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("ON_DEMAND_COOLDOWN", 0.3)
    fake_model.handler = echo_translator("EN: ")
    alpha, beta = fake_discord.channels[3001], fake_discord.channels[4001]
    a = await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    b = await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.until(lambda: alpha.sent and beta.sent)
    await fake_discord.settle()
    await fake_discord.edit(a, GERMAN_2)
    await fake_discord.edit(b, GERMAN_3)
    await fake_discord.delete(b)
    await fake_discord.settle()
    assert b.id not in flow_bot._held_edits and len(beta.sent) == 1 and len(fake_model.requests) == 3
