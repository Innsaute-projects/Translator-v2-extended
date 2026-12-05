"""Bug hunt CM (task 13): the /autotranslate and /glossary groups (translatebot/commands/moderation.py, glossary.py).
xfail-strict tests show findings in tasks/findings/CM.md; unmarked tests pin correct behaviour."""
import time

import pytest


def mod_in(fake_discord, guild_id=111, channel_id=3000, user_id=205):
    return fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])


# --- BH-CM-5: the glossary has no size limit -------------------------------------------------------------------------

@pytest.mark.finding("BH-CM-5")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-5")
async def test_glossary_list_still_answers_after_many_terms(flow_bot, fake_discord):
    for n in range(30):  # 30 terms of 80 characters: every add is accepted
        add = await fake_discord.command("glossary add", mod_in(fake_discord), term=f"term{n:02d}-" + "x" * 74)
        assert add.last.content.startswith("✅ Added")
    listing = await fake_discord.command("glossary list", mod_in(fake_discord, user_id=206), reraise=False)
    # Today the 2,500-character list is over Discord's 2,000-character message limit: HTTP 400, generic error reply.
    assert listing.error is None, repr(listing.error)


@pytest.mark.finding("BH-CM-5")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-5")
async def test_glossary_add_of_a_long_term_is_refused_not_saved_behind_an_error(flow_bot, fake_discord):
    term = "y" * 3000
    interaction = await fake_discord.command("glossary add", mod_in(fake_discord), reraise=False, term=term)
    # Today the term is saved, then the "✅ Added `…`" reply is over 2,000 characters: the mod sees the generic error.
    assert interaction.error is None, repr(interaction.error)
    assert term not in flow_bot.glossary.terms(111) or interaction.last.content.startswith("✅")


# --- BH-CM-8: mute durations are not bounded -------------------------------------------------------------------------

@pytest.mark.finding("BH-CM-8")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-8")
async def test_a_zero_mute_duration_is_refused(flow_bot, fake_discord):
    frieda = fake_discord.member_of(111, 206)
    interaction = await fake_discord.command("autotranslate mute", mod_in(fake_discord), user=frieda, duration="0m")
    # Today the reply says "muted for 0m" while the mute has already expired.
    assert interaction.last.content.startswith("❌") or flow_bot.mute.is_muted(111, 206)


@pytest.mark.finding("BH-CM-8")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-8")
async def test_a_huge_mute_duration_gets_a_clear_answer(flow_bot, fake_discord):
    frieda = fake_discord.member_of(111, 206)
    interaction = await fake_discord.command(
        "autotranslate mute", mod_in(fake_discord), reraise=False, user=frieda, duration="9" * 320 + "d")
    # Today time.time() + seconds raises OverflowError: the generic "Something went wrong" reply.
    assert interaction.error is None, repr(interaction.error)


async def test_a_seven_day_mute_lasts_seven_days(flow_bot, fake_discord):
    frieda = fake_discord.member_of(111, 206)
    before = time.time()
    await fake_discord.command("autotranslate mute", mod_in(fake_discord), user=frieda, duration="7d")
    expiry = flow_bot.mute.mutes[111][206]
    assert before + 7 * 86400 <= expiry <= time.time() + 7 * 86400


# --- BH-CM-11: /autotranslate list cuts long lists mid-line --------------------------------------------------------

@pytest.mark.finding("BH-CM-11")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-11")
async def test_autotranslate_list_cuts_at_a_line_and_counts_the_rest(flow_bot, fake_discord):
    for n in range(60):  # 60 indefinite mutes of ids that are not members: "`<id>` (left server) (indefinitely)"
        flow_bot.mute.mute(111, 700000000000000000 + n, None)
    interaction = await fake_discord.command("autotranslate list", mod_in(fake_discord))
    field = interaction.last.embed.fields[2].value
    *shown, tail = field.split("\n")
    assert all(line.endswith("(indefinitely)") for line in shown), shown[-1]
    hidden = 62 - len(shown)  # the 2 fixture mutes plus our 60
    assert tail == f"…and {hidden} more"


async def test_autotranslate_list_fits_a_short_list_whole(flow_bot, fake_discord):
    interaction = await fake_discord.command("autotranslate list", mod_in(fake_discord))
    assert interaction.last.embed.fields[2].name == "Muted by a mod (2)"
    assert "…" not in interaction.last.embed.fields[2].value


# --- channel settings and other servers (pinned: correct today) ---------------------------------------------------

async def test_autotranslate_in_one_server_leaves_the_other_alone(flow_bot, fake_discord):
    await fake_discord.command("autotranslate server", mod_in(fake_discord, 222, 4000), enabled="on")
    await fake_discord.command("autotranslate channel", mod_in(fake_discord, 222, 4000), enabled="off")
    assert flow_bot.auto_translate.is_enabled(111, 3000) is True
    assert flow_bot.auto_translate.is_enabled(222, 4000) is False


async def test_glossary_terms_stay_in_their_server(flow_bot, fake_discord):
    await fake_discord.command("glossary add", mod_in(fake_discord, 222, 4000), term="BetaOnly")
    assert "BetaOnly" not in flow_bot.glossary.terms(111)
    listing = await fake_discord.command("glossary list", mod_in(fake_discord, 111, 3000, 206))
    assert "BetaOnly" not in listing.last.content
