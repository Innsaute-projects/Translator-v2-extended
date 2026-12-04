"""Bot batching types: pending messages, translation batches and queued items."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import discord

from translatebot.api.parsing import TranslationItem


@dataclass
class PendingMessage:
    message: discord.Message
    detected_language: str = "?"
    forced: bool = False
    updated: bool = False
    public: bool = False
    requested_by: str = ""
    interactions: List[discord.Interaction] = field(default_factory=list)

    @property
    def posts_publicly(self) -> bool:
        return not self.forced or self.public

    def absorb(self, other: "PendingMessage") -> None:
        """Merge a duplicate request for the same message into this one. If either wanted a public post, it stays public."""
        self.interactions.extend(other.interactions)
        self.forced = self.forced and other.forced
        self.public = self.public or other.public
        if other.updated:
            self.message, self.detected_language, self.updated = other.message, other.detected_language, True


@dataclass
class TranslationBatch:
    messages: List[PendingMessage] = field(default_factory=list)
    task: Optional[asyncio.Task] = None
    opened_at: float = field(default_factory=time.monotonic)


QueuedItem = Tuple[PendingMessage, TranslationItem]
