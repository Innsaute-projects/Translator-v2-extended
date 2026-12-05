"""Bug hunt TX: translatebot/text.py (detection, durations, message links). Findings are in tasks/findings/TX.md.
Tests without a marker pin correct behaviour."""
import pytest

from translatebot.config import cfg
from translatebot.stores.guild import MuteStore
from translatebot.text import (
    _clean_for_detection, _parse_duration, _parse_message_link, detect_foreign_language,
)


# --- BH-TX-4: durations without sane bounds ---

@pytest.mark.finding("BH-TX-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-4")
def test_zero_duration_is_refused():
    assert _parse_duration("0m") is None


@pytest.mark.finding("BH-TX-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-4")
def test_absurdly_long_duration_is_refused(data_dir):
    seconds = _parse_duration("9" * 400 + "d")
    # either refused here, or the mute store can take it (it raises OverflowError today)
    assert seconds is None


@pytest.mark.finding("BH-TX-4")
@pytest.mark.xfail(strict=True, raises=OverflowError, reason="BH-TX-4")
def test_parsed_duration_can_be_stored(data_dir):
    MuteStore().mute(111, 206, _parse_duration("9" * 400 + "d"))


@pytest.mark.finding("BH-TX-4")
@pytest.mark.xfail(strict=True, raises=ValueError, reason="BH-TX-4")
def test_five_thousand_digit_duration_is_refused_not_a_crash():
    assert _parse_duration("9" * 5000 + "d") is None


@pytest.mark.finding("BH-TX-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-4")
async def test_mute_with_zero_duration_does_not_claim_success(flow_bot, fake_discord):
    ia = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration="0m")
    assert not ia.last.content.startswith("✅") or flow_bot.mute.is_muted(111, 206)


@pytest.mark.parametrize("raw, seconds", [("30s", 30), ("5m", 300), ("2h", 7200), ("7d", 604800), (" 3H ", 10800)])
def test_duration_units(raw, seconds):
    assert _parse_duration(raw) == seconds


@pytest.mark.parametrize("raw", ["", "5", "1w", "1.5h", "-5m", "1h30m"])
def test_duration_rejects_other_shapes(raw):
    assert _parse_duration(raw) is None


# --- BH-TX-13: message link parsing ---

@pytest.mark.finding("BH-TX-13")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-13")
@pytest.mark.parametrize("link", [
    "https://discord.com/channels/1/2/3?x=1",
    "<https://discord.com/channels/1/2/3>",
])
def test_link_with_query_or_angle_brackets_is_understood(link):
    assert _parse_message_link(link) == (2, 3)


@pytest.mark.finding("BH-TX-13")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-13")
def test_text_ending_in_digits_is_not_a_message_id():
    assert _parse_message_link("abc456") is None


def test_link_and_bare_id():
    assert _parse_message_link("https://discord.com/channels/1/2/3") == (2, 3)
    assert _parse_message_link(" 777 ") == (None, 777)
    assert _parse_message_link("nonsense") is None


# --- detection ---

@pytest.mark.finding("BH-TX-12")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-12")
def test_short_english_chat_is_not_called_foreign():
    wrong = {m: detect_foreign_language(m) for m in
             ("just a moment please", "see you later guys", "nice play man", "oh my god no way")}
    assert {m: lang for m, lang in wrong.items() if lang} == {}


def test_english_sentence_is_not_foreign():
    assert detect_foreign_language("hello there, how is everyone doing today?") is None


@pytest.mark.finding("BH-TX-14")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-14")
def test_indonesian_chat_is_detected_as_indonesian():
    assert detect_foreign_language("wkwk iya bang nanti malam kita main bareng ya") == "id"


def test_other_indonesian_is_detected_correctly():
    assert detect_foreign_language("terima kasih banyak ya sudah membantu saya kemarin") == "id"


@pytest.mark.finding("BH-TX-16")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-16")
def test_short_chinese_sentence_is_detected():
    assert detect_foreign_language("你吃饭了吗朋友") == "zh-cn"


def test_short_chinese_is_detected_when_the_minimum_is_one():
    cfg.MIN_TEXT_LENGTH = 1
    assert detect_foreign_language("你吃饭了吗朋友") == "zh-cn"


@pytest.mark.finding("BH-TX-19")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-19")
def test_timestamps_and_command_mentions_are_ignored_by_detection():
    for text in ("</ask:123456789>", "<t:1700000000:F> <t:1700000000:R>"):
        assert _clean_for_detection(text) == "", text
        assert detect_foreign_language(text) is None, text


def test_links_mentions_and_code_are_ignored():
    assert _clean_for_detection("see https://example.com <@123> `x`") == "see"
