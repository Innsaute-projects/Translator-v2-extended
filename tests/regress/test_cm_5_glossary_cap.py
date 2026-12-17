"""D2 (BH-ST-12, BH-CM-5, BH-TX-11): the glossary is capped, and /glossary list pages."""
import json

from translatebot.config import GLOSSARY_MAX_TERM_CHARS, GLOSSARY_MAX_TERMS


def mod(fake_discord, guild_id=111, channel_id=3000, user_id=205):
    return fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])


async def add(fake_discord, term, **where):
    return (await fake_discord.command("glossary add", mod(fake_discord, **where), term=term)).last.content


async def test_a_term_over_the_length_cap_is_refused(flow_bot, fake_discord):
    reply = await add(fake_discord, "x" * (GLOSSARY_MAX_TERM_CHARS + 1))
    assert reply == "❌ Keep a term to 50 characters or fewer."
    assert await add(fake_discord, "x" * GLOSSARY_MAX_TERM_CHARS) == f"✅ Added `{'x' * 50}` to the glossary."


async def test_a_full_glossary_refuses_new_terms_but_not_removal(flow_bot, fake_discord, data_dir):
    for n in range(GLOSSARY_MAX_TERMS - len(flow_bot.glossary.terms(111))):
        assert (await add(fake_discord, f"t{n}")).startswith("✅")
    revision = flow_bot.revision
    assert await add(fake_discord, "one more") == "❌ The glossary is full (100 terms). Remove one first."
    assert flow_bot.revision == revision and len(flow_bot.glossary.terms(111)) == GLOSSARY_MAX_TERMS
    assert (await fake_discord.command("glossary remove", mod(fake_discord), term="t0")).last.content.startswith("✅")
    assert (await add(fake_discord, "one more")).startswith("✅")


async def test_a_glossary_already_over_the_cap_is_kept_and_only_refuses_new_terms(data_dir, flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = [f"t{n}-" + "x" * 80 for n in range(GLOSSARY_MAX_TERMS + 5)]
    flow_bot.glossary.save()
    from translatebot.stores.guild import GlossaryStore
    assert len(GlossaryStore().terms(111)) == GLOSSARY_MAX_TERMS + 5
    assert await add(fake_discord, "new") == "❌ The glossary is full (100 terms). Remove one first."


async def test_glossary_add_and_remove_need_an_activated_server(flow_bot, fake_discord, data_dir):
    before = json.loads((data_dir / "glossary.json").read_text(encoding="utf-8"))
    denial = "This server must be activated with `/password` first."
    ia = mod(fake_discord, 333, 5000)
    assert (await fake_discord.command("glossary add", ia, term="Nope")).last.content == denial
    ia = mod(fake_discord, 333, 5000)
    assert (await fake_discord.command("glossary remove", ia, term="Nope")).last.content == denial
    assert json.loads((data_dir / "glossary.json").read_text(encoding="utf-8")) == before


async def test_a_short_glossary_lists_on_one_page_without_a_footer(flow_bot, fake_discord):
    listing = await fake_discord.command("glossary list", mod(fake_discord, user_id=206))
    assert listing.last.content == "**Glossary:**\n• Kirito\n• GG"


async def test_a_long_glossary_lists_in_pages_under_2000_characters(flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = [f"t{n:03d}-" + "x" * 44 for n in range(100)]  # 100 terms of 50 characters
    pages = [(await fake_discord.command("glossary list", mod(fake_discord, user_id=206), page=page)).last.content
             for page in (1, 2, 3)]
    assert all(len(reply) < 2000 for reply in pages)
    assert [reply.rsplit("\n", 1)[1] for reply in pages] == [
        f"-# Page {p} of 3. Use `page:` to see more." for p in (1, 2, 3)]
    listed = [line for reply in pages for line in reply.split("\n") if line.startswith("• ")]
    assert listed == [f"• {t}" for t in flow_bot.glossary.terms(111)]


async def test_a_page_past_the_end_shows_the_last_page(flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = [f"t{n:03d}-" + "x" * 44 for n in range(100)]
    last = (await fake_discord.command("glossary list", mod(fake_discord, user_id=206), page=3)).last.content
    beyond = (await fake_discord.command("glossary list", mod(fake_discord, user_id=206), page=99)).last.content
    assert beyond == last and beyond.endswith("-# Page 3 of 3. Use `page:` to see more.")


async def test_page_zero_shows_the_first_page(flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = [f"t{n:03d}-" + "x" * 44 for n in range(100)]
    reply = (await fake_discord.command("glossary list", mod(fake_discord, user_id=206), page=0)).last.content
    assert "-# Page 1 of " in reply


async def test_an_over_long_old_term_cannot_break_the_list(flow_bot, fake_discord):
    flow_bot.glossary.guilds[111] = ["y" * 5000, "short"]
    listing = await fake_discord.command("glossary list", mod(fake_discord, user_id=206), reraise=False)
    assert listing.error is None and len(listing.last.content) < 2000
