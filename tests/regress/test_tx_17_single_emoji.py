"""BH-TX-17 (decisions.md W3-9): FORCE_TRANSLATE_EMOJI is one emoji (flags, skin tones, joined and keycap emoji, custom
server emoji included) or empty; anything else is refused."""
import pytest

from translatebot.config import _force_emoji


@pytest.mark.parametrize("raw", ["🌐", "👍🏽", "🇯🇵", "👨‍👩‍👧", "❤️", "1️⃣", "🏴󠁧󠁢󠁳󠁣󠁴󠁿", "‼️", "ℹ️", "↔️", "〰️", "<:flag:123>", "<a:spin:456>"])
def test_one_emoji_is_accepted(raw):
    assert _force_emoji(raw) == raw


@pytest.mark.parametrize("raw", ["!!", "日本語", "😀😀", "a", "1", "🇯", "👍 👍", "👨‍", "x🌐", "!!", "‼", "a\ufe0f"])
def test_anything_else_is_refused(raw):
    with pytest.raises(ValueError, match="must be a single emoji"):
        _force_emoji(raw)


def test_off_words_turn_it_off():
    assert _force_emoji("off") == "" and _force_emoji("") == ""
