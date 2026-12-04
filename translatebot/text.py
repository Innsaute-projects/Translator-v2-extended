"""STUB (kickoff): re-exports from translatebot._legacy. Task 1 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    _URL_RE,
    _MENTION_RE,
    _INLINE_EMOJI_RE,
    _CODE_RE,
    _MESSAGE_LINK_RE,
    SHORTHAND_WORDS,
    _clean_for_detection,
    _is_shorthand,
    detect_foreign_language,
    _channel_is_watched,
    _emoji_key,
    _parse_duration,
    _parse_message_link,
    _truncate,
    _normalize_language_arg,
    _chunk_lines,
)

__all__ = ['_URL_RE', '_MENTION_RE', '_INLINE_EMOJI_RE', '_CODE_RE', '_MESSAGE_LINK_RE', 'SHORTHAND_WORDS', '_clean_for_detection', '_is_shorthand', 'detect_foreign_language', '_channel_is_watched', '_emoji_key', '_parse_duration', '_parse_message_link', '_truncate', '_normalize_language_arg', '_chunk_lines']
