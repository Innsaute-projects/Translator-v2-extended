"""BH-TX-4 (with BH-ST-9, BH-CM-8), decisions.md W1: a mute duration is more than 0 and at most 365d."""
import pytest

from translatebot.config import MAX_MUTE_SECONDS
from translatebot.text import _is_duration_shape, _parse_duration

RANGE_REPLY = "❌ Duration must be between 1s and 365d. Leave it empty to mute indefinitely."
FORMAT_REPLY = "❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`."


def test_the_longest_allowed_duration_is_365_days():
    assert _parse_duration("365d") == MAX_MUTE_SECONDS
    assert _parse_duration(f"{MAX_MUTE_SECONDS + 1}s") is None


@pytest.mark.parametrize("raw, shaped", [("0m", True), ("9" * 5000 + "d", True), ("abc", False), ("1.5h", False)])
def test_shape_tells_out_of_range_from_malformed(raw, shaped):
    assert _is_duration_shape(raw) is shaped


@pytest.mark.parametrize("duration, reply", [("0m", RANGE_REPLY), ("9" * 5000 + "d", RANGE_REPLY), ("abc", FORMAT_REPLY)])
async def test_mute_replies(flow_bot, fake_discord, duration, reply):
    ia = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("autotranslate mute", ia, user=fake_discord.member_of(111, 206), duration=duration)
    assert ia.last.content == reply
