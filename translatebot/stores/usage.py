"""Usage stores: stats, command sync and ask configuration."""

from typing import Any, Dict, Set

import discord

from translatebot.config import OWNER_USER_ID
from translatebot.stores.base import JsonStore


def _empty_stats() -> dict:
    """A guild's counters before anything has happened (also the defaults for entries missing a key)."""
    return {"total": 0, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 0}


class StatsStore(JsonStore):
    """Counters change too often to write on every call: records mark the store dirty and save_if_dirty() writes."""
    filename = "stats.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, dict] = {int(gid): stats for gid, stats in raw.items()}
        self.dirty = False

    def dump(self) -> Any:
        return {str(gid): stats for gid, stats in self.guilds.items()}

    def get(self, guild_id: int) -> dict:
        """A copy of the guild's counters with any missing keys filled in. Reading never creates an entry."""
        stats = {**_empty_stats(), **self.guilds.get(guild_id, {})}
        stats["by_language"] = dict(stats["by_language"])  # a copy: editing the result must not skip the dirty flag
        return stats

    def _bump(self, guild_id: int, key: str) -> dict:
        """Add one to a counter (creating the guild's entry), mark the store dirty and return the entry."""
        entry = self.guilds.setdefault(guild_id, _empty_stats())
        entry[key] = entry.get(key, 0) + 1
        self.dirty = True
        return entry

    def save_if_dirty(self) -> None:
        """Write the file if a counter changed. Stays dirty when the write fails, so the next call retries."""
        if self.dirty:
            self.dirty = not self.save()

    def record_translation(self, guild_id: int, source_language: str) -> None:
        """Count one translation under its source language; the first one also stamps `since`."""
        entry = self._bump(guild_id, "total")
        by_language = entry.setdefault("by_language", {})
        by_language[source_language] = by_language.get(source_language, 0) + 1
        entry["since"] = entry.get("since") or discord.utils.utcnow().isoformat()

    def record_api_call(self, guild_id: int) -> None:
        """Count one request to the model API."""
        self._bump(guild_id, "api_calls")

    def record_cache_hit(self, guild_id: int) -> None:
        """Count one translation served from the cache."""
        self._bump(guild_id, "cache_hits")


class CommandSyncStore(JsonStore):
    """Fingerprint of the slash commands last synced to Discord."""
    filename = "command_sync.json"

    def load(self, raw: Any) -> None:
        self.fingerprint = str(raw.get("fingerprint") or "")

    def dump(self) -> Any:
        return {"fingerprint": self.fingerprint}


class AskConfigStore(JsonStore):
    """The owner's /ask system prompt ('' = default), who else may use /ask, and today's usage."""
    filename = "ask_config.json"

    def load(self, raw: Any) -> None:
        self.system_prompt = str(raw.get("system_prompt") or "")
        self.allowed_user_ids: Set[int] = {int(uid) for uid in raw.get("allowed_user_ids", [])}
        self.access_enabled = bool(raw.get("access_enabled", False))
        self.usage_day = str(raw.get("usage_day") or "")
        self.usage_count = int(raw.get("usage_count", 0))

    def dump(self) -> Any:
        return {
            "system_prompt": self.system_prompt,
            "allowed_user_ids": sorted(self.allowed_user_ids),
            "access_enabled": self.access_enabled,
            "usage_day": self.usage_day,
            "usage_count": self.usage_count,
        }

    def can_use(self, user_id: int) -> bool:
        """The owner always may; everyone else only while access is enabled and they are on the allow list."""
        return user_id == OWNER_USER_ID or (self.access_enabled and user_id in self.allowed_user_ids)

    def use_daily_quota(self, limit: int) -> bool:
        """Count one /ask call against today's (UTC) limit. 0 = unlimited. False if the limit is reached."""
        today = discord.utils.utcnow().date().isoformat()
        if self.usage_day != today:
            self.usage_day, self.usage_count = today, 0
        if limit and self.usage_count >= limit:
            return False
        self.usage_count += 1
        self.save()
        return True

    def set_system_prompt(self, prompt: str) -> None:
        """Store the owner's prompt, trimmed ('' goes back to the default)."""
        self.system_prompt = prompt.strip()
        self.save()

    def set_access_enabled(self, enabled: bool) -> None:
        """Switch the allow list on or off."""
        self.access_enabled = enabled
        self.save()

    def allow(self, user_id: int) -> bool:
        """False if the user was already allowed."""
        if user_id in self.allowed_user_ids:
            return False
        self.allowed_user_ids.add(user_id)
        self.save()
        return True

    def disallow(self, user_id: int) -> bool:
        """False if the user wasn't on the list."""
        if user_id not in self.allowed_user_ids:
            return False
        self.allowed_user_ids.discard(user_id)
        self.save()
        return True
