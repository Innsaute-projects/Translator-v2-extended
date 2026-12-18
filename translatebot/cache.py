"""Translation result type, bounded in-memory cache and bounded dict."""

from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Optional, Tuple

import discord

from translatebot.config import CACHE_MAX_CHARS, CACHE_MAX_ENTRIES


@dataclass
class TranslationResult:
    """What the model returned for one text: the translation, its source language, an optional note and, when the
    user asked a question about the text, the answer."""
    translation: str
    source_language: str = "unknown"
    note: str = ""
    answer: str = ""
    failed: bool = False
    skipped: bool = False


class TranslationCache:
    """LRU of (message_id, target_language) -> result, capped by entry count and total characters.

    Entries remember the text they were made from, so an edited message never gets a stale translation.
    """

    def __init__(self, max_entries: int = CACHE_MAX_ENTRIES, max_chars: int = CACHE_MAX_CHARS):
        self.max_entries = max_entries
        self.max_chars = max_chars
        self.total_chars = 0
        self._entries: "OrderedDict[Tuple[int, str], Tuple[TranslationResult, int, str]]" = OrderedDict()

    def __len__(self) -> int:
        return len(self._entries)

    @staticmethod
    def _size(entry: Tuple[TranslationResult, int, str]) -> int:
        result, _, source_text = entry
        return len(result.translation) + len(result.note) + len(source_text)

    def _pop(self, key: Tuple[int, str]) -> None:
        self.total_chars -= self._size(self._entries.pop(key))

    def get(self, message: discord.Message, language: str, revision: int) -> Optional[TranslationResult]:
        """The cached result, or None. An entry made under another config `revision` or from other text is dropped."""
        key = (message.id, language)
        entry = self._entries.get(key)
        if entry is None:
            return None
        result, entry_revision, source_text = entry
        if entry_revision != revision or source_text != message.content:
            self._pop(key)
            return None
        self._entries.move_to_end(key)
        return result

    def put(self, message_id: int, text: str, language: str, result: TranslationResult, revision: int) -> None:
        """Cache `result` as the translation of `text`, the exact text that was sent for translation."""
        key = (message_id, language)
        if key in self._entries:
            self._pop(key)
        entry = (result, revision, text)
        if self._size(entry) > self.max_chars:
            return  # alone larger than the whole cache: storing it would only push every other entry out first
        self._entries[key] = entry
        self.total_chars += self._size(entry)
        while self._entries and (len(self._entries) > self.max_entries or self.total_chars > self.max_chars):
            self._pop(next(iter(self._entries)))

    def invalidate(self, message_id: int) -> None:
        """Forget every language of one message (it was edited or deleted)."""
        for key in [key for key in self._entries if key[0] == message_id]:
            self._pop(key)


class BoundedDict(OrderedDict):
    """Remembers the most recent `limit` keys."""

    def __init__(self, limit: int):
        super().__init__()
        self.limit = limit

    def remember(self, key: Any, value: Any = True) -> None:
        """Set `key` as the newest entry and drop the oldest beyond the limit (plain item assignment doesn't)."""
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.limit:
            self.popitem(last=False)
