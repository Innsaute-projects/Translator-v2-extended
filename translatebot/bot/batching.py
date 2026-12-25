"""Bot batching types: pending messages, translation batches and queued items."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import discord

from translatebot.api.parsing import TranslationItem
from translatebot.config import GuildSettings


@dataclass
class PendingMessage:
    """One request to translate a message into TARGET_LANGUAGE.

    `forced` requests (context menu, reaction) translate whatever the language; they post publicly only if `public`,
    otherwise the result goes only to `interactions` (the users who asked). `updated` marks an edited message.
    `requested_by` names who reacted, for the embed footer. `settings` is the snapshot of the flush that queued it:
    its translation call, cache entry and post all use it (None until a flush sets it).
    """

    message: discord.Message
    detected_language: str = "?"
    forced: bool = False
    updated: bool = False
    public: bool = False
    requested_by: str = ""
    interactions: List[discord.Interaction] = field(default_factory=list)
    settings: Optional[GuildSettings] = None

    @property
    def asked(self) -> bool:
        """True when a person asked for this translation (context menu or reaction), even if merged with an
        auto-translation."""
        return self.forced or bool(self.interactions) or bool(self.requested_by)

    @property
    def posts_publicly(self) -> bool:
        """Auto-translations always post in the channel; forced ones only when asked to."""
        return not self.forced or self.public

    def absorb(self, other: "PendingMessage") -> None:
        """Merge a duplicate request for the same message into this one. If either wanted a public post, it stays public."""
        self.interactions.extend(other.interactions)
        self.forced = self.forced and other.forced
        self.public = self.public or other.public
        self.requested_by = self.requested_by or other.requested_by
        if other.updated:
            self.message, self.detected_language, self.updated = other.message, other.detected_language, True


@dataclass
class TranslationBatch:
    """The open batch of one channel: its requests, the timer task that will flush it, and when it was opened."""

    messages: List[PendingMessage] = field(default_factory=list)
    task: Optional[asyncio.Task] = None
    opened_at: float = field(default_factory=time.monotonic)


QueuedItem = Tuple[PendingMessage, TranslationItem]
"""A request and the exact text (plus context) sent for it; the text is compared later to spot edits."""
