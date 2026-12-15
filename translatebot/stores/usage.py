"""Usage stores: stats, command sync and ask configuration."""

from typing import Any, Dict, Set, Tuple

import discord

from translatebot.config import OWNER_USER_ID
from translatebot.stores.base import JsonStore, _checked, _snowflake


def _empty_stats() -> dict:
    """A guild's counters before anything has happened (also the defaults for entries missing a key)."""
    return {"total": 0, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 0}


class StatsStore(JsonStore):
    """Counters change too often to write on every call: records mark the store dirty and save_if_dirty() writes."""
    filename = "stats.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, dict] = {}
        for gid, stats in raw.items():
            with self._skip_if_bad(f"guild {gid!r}"):
                self.guilds[_snowflake(gid)] = self._read_counters(gid, _checked(stats, dict))
        self.dirty = False

    def _read_counters(self, gid: str, stats: dict) -> dict:
        """One guild's counters as saved, in their order, less each bad one (get() then fills in its default)."""
        kept: dict = {}
        for key, value in stats.items():
            with self._skip_if_bad(f"guild {gid!r} {key}"):
                if key in ("total", "api_calls", "cache_hits"):
                    kept[key] = _checked(value, int)
                elif key == "since":
                    kept[key] = _checked(value, str, type(None))
                elif key == "by_language":
                    counts: Dict[str, int] = {}
                    for language, count in _checked(value, dict).items():
                        with self._skip_if_bad(f"guild {gid!r} by_language {language!r}"):
                            counts[language] = _checked(count, int)
                    kept[key] = counts
                else:
                    kept[key] = value
        return kept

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
    """/ask settings: the owner's system prompt ('' = default), per-user prompts, who may use /ask, today's usage.

    `system_prompt` is the owner's own prompt (it applies to the owner only). `system_user_ids` are the allowed users
    who may set a prompt of their own; their prompts live in `user_system_prompts`.
    """
    filename = "ask_config.json"

    def load(self, raw: Any) -> None:
        # Each field is checked on its own; a bad one falls back to its default (access off, no IDs, no prompt).
        self.system_prompt: str = self._field(raw, "system_prompt", "", str)
        self.allowed_user_ids: Set[int] = self._id_set(raw, "allowed_user_ids")
        self.access_enabled: bool = self._field(raw, "access_enabled", False, bool)
        self.usage_day: str = self._field(raw, "usage_day", "", str)
        self.usage_count: int = self._field(raw, "usage_count", 0, int)
        self.user_system_prompts: Dict[int, str] = {}
        for uid, prompt in self._field(raw, "user_system_prompts", {}, dict).items():
            with self._skip_if_bad(f"user_system_prompts {uid!r}"):
                if _checked(prompt, str):
                    self.user_system_prompts[_snowflake(uid)] = prompt
        self.system_user_ids: Set[int] = self._id_set(raw, "system_user_ids")

    def dump(self) -> Any:
        return {
            "system_prompt": self.system_prompt,
            "allowed_user_ids": sorted(self.allowed_user_ids),
            "access_enabled": self.access_enabled,
            "usage_day": self.usage_day,
            "usage_count": self.usage_count,
            "user_system_prompts": {str(uid): self.user_system_prompts[uid] for uid in sorted(self.user_system_prompts)},
            "system_user_ids": sorted(self.system_user_ids),
        }

    def can_use(self, user_id: int) -> bool:
        """The owner always may; everyone else only while access is enabled and they are on the allow list."""
        return user_id == OWNER_USER_ID or (self.access_enabled and user_id in self.allowed_user_ids)

    def can_set_system_prompt(self, user_id: int) -> bool:
        """The owner always may; an allowed user only with the system-prompt permission (and while access is on)."""
        return user_id == OWNER_USER_ID or (self.can_use(user_id) and user_id in self.system_user_ids)

    def effective_system_prompt(self, user_id: int) -> Tuple[str, str]:
        """The saved /ask system prompt for this user and where it comes from: 'own', 'owner' or 'default' ('' prompt).

        `system_prompt` applies to the owner only. Anyone else gets their own prompt while they may set one right now
        (stored prompts of users without the permission stay on disk but are not applied), else the built-in default.
        """
        if user_id == OWNER_USER_ID:
            return (self.system_prompt, "owner") if self.system_prompt else ("", "default")
        if self.can_set_system_prompt(user_id) and self.user_system_prompts.get(user_id):
            return self.user_system_prompts[user_id], "own"
        return "", "default"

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

    def set_user_system_prompt(self, user_id: int, prompt: str) -> None:
        """Store one user's own prompt, trimmed ('' clears it, so the built-in default applies again)."""
        prompt = prompt.strip()
        if prompt:
            self.user_system_prompts[user_id] = prompt
        else:
            self.user_system_prompts.pop(user_id, None)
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

    def grant_system(self, user_id: int) -> bool:
        """Let an allowed user set their own prompt. False if they already could."""
        if user_id in self.system_user_ids:
            return False
        self.system_user_ids.add(user_id)
        self.save()
        return True

    def revoke_system(self, user_id: int) -> bool:
        """Take the permission away and delete the user's prompt. False if they had neither."""
        had_permission = user_id in self.system_user_ids
        had_prompt = user_id in self.user_system_prompts
        if not (had_permission or had_prompt):
            return False
        self.system_user_ids.discard(user_id)
        self.user_system_prompts.pop(user_id, None)
        self.save()
        return True

    def disallow(self, user_id: int) -> bool:
        """Remove the user from the list, together with their permission and prompt. False if they weren't on it."""
        was_listed = user_id in self.allowed_user_ids
        changed = was_listed or user_id in self.system_user_ids or user_id in self.user_system_prompts
        self.allowed_user_ids.discard(user_id)
        self.system_user_ids.discard(user_id)
        self.user_system_prompts.pop(user_id, None)
        if changed:
            self.save()
        return was_listed
