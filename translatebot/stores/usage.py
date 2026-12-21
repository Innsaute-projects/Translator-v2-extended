"""Usage stores: stats, command sync and ask configuration."""

from typing import Any, Dict, Set, Tuple

import discord

from translatebot.config import OWNER_USER_ID, normalize_language
from translatebot.stores.base import JsonStore, _checked, _snowflake


def _today() -> str:
    """Today's date in UTC ("2026-12-21"): the day the daily counters belong to."""
    return discord.utils.utcnow().date().isoformat()


def _empty_stats() -> dict:
    """A guild's counters before anything has happened (also the defaults for entries missing a key).
    `api_calls_today` belongs to the day `api_calls_day`; `not_needed` counts auto-translations the model skipped."""
    return {"total": 0, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 0,
            "api_calls_day": "", "api_calls_today": 0, "not_needed": 0}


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
                if key in ("total", "api_calls", "cache_hits", "api_calls_today", "not_needed"):
                    kept[key] = _checked(value, int)
                elif key == "api_calls_day":
                    kept[key] = _checked(value, str)
                elif key == "since":
                    kept[key] = _checked(value, str, type(None))
                elif key == "by_language":
                    counts: Dict[str, int] = {}
                    for language, count in _checked(value, dict).items():
                        with self._skip_if_bad(f"guild {gid!r} by_language {language!r}"):
                            # Rows saved under a model's raw label ("French", "FR") merge into the normalised code.
                            code = normalize_language(language)
                            counts[code] = counts.get(code, 0) + _checked(count, int)
                    kept[key] = counts
                else:
                    kept[key] = value
        return kept

    def dump(self) -> Any:
        return {str(gid): stats for gid, stats in self.guilds.items()}

    def get(self, guild_id: int) -> dict:
        """A copy of the guild's counters with any missing keys filled in and an earlier day's `api_calls_today` as 0.
        Reading never creates an entry."""
        stats = {**_empty_stats(), **self.guilds.get(guild_id, {})}
        if stats["api_calls_day"] != _today():
            stats["api_calls_today"] = 0
        stats["by_language"] = dict(stats["by_language"])  # a copy: editing the result must not skip the dirty flag
        return stats

    def _bump(self, guild_id: int, key: str) -> dict:
        """Add one to a counter (creating the guild's entry), mark the store dirty and return the entry."""
        entry = self.guilds.setdefault(guild_id, _empty_stats())
        entry[key] = entry.get(key, 0) + 1
        self.dirty = True
        return entry

    def forget_guild(self, guild_id: int) -> bool:
        """Drop the counters of a server the bot has left (saved at once). False if there were none."""
        if self.guilds.pop(guild_id, None) is None:
            return False
        self.dirty = not self.save()
        return True

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self.guilds)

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
        """Count one request to the model API, in total and for today (UTC)."""
        entry = self._bump(guild_id, "api_calls")
        if entry.get("api_calls_day") != _today():
            entry["api_calls_day"], entry["api_calls_today"] = _today(), 0
        entry["api_calls_today"] = entry.get("api_calls_today", 0) + 1

    def record_not_needed(self, guild_id: int) -> None:
        """Count one auto-translation the model skipped: the message was in the target language after all, or was only
        filler or gibberish."""
        self._bump(guild_id, "not_needed")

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


def _non_negative(value: int) -> int:
    """`value`, or ValueError when it is below 0."""
    if value < 0:
        raise ValueError("expected 0 or more")
    return value


def _at_least_one(value: int) -> int:
    """`value`, or ValueError when it is below 1."""
    if value < 1:
        raise ValueError("expected 1 or more")
    return value


class AskConfigStore(JsonStore):
    """/ask settings: the owner's system prompt ('' = default), per-user prompts, who may use /ask, and its usage.

    The daily quota is per user: `usage_counts` holds each user's calls today (all reset when `usage_day` changes) and
    `daily_limits` the owner's own limit for single users (a user without an entry has the default limit).
    `total_counts` holds each user's calls since the day `total_since` ('' before the first one); it is never reset, and
    stays when the user is removed.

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
        # An old file's single `usage_count` is not read: the counters now live per user and start empty.
        self.usage_counts: Dict[int, int] = self._counts(raw, "usage_counts")
        if "total_counts" in raw:
            self.total_counts: Dict[int, int] = self._counts(raw, "total_counts")
            self.total_since: str = self._field(raw, "total_since", "", str)
        else:  # a file from before the totals: they start with the calls of its last day
            self.total_counts, self.total_since = dict(self.usage_counts), self.usage_day if self.usage_counts else ""
        self.daily_limits: Dict[int, int] = {}
        for uid, limit in self._field(raw, "daily_limits", {}, dict).items():
            with self._skip_if_bad(f"daily_limits {uid!r}"):
                self.daily_limits[_snowflake(uid)] = _at_least_one(_checked(limit, int))
        self.user_system_prompts: Dict[int, str] = {}
        for uid, prompt in self._field(raw, "user_system_prompts", {}, dict).items():
            with self._skip_if_bad(f"user_system_prompts {uid!r}"):
                if _checked(prompt, str):
                    self.user_system_prompts[_snowflake(uid)] = prompt
        self.system_user_ids: Set[int] = self._id_set(raw, "system_user_ids")

    def _counts(self, raw: dict, key: str) -> Dict[int, int]:
        """A saved {"<user>": calls} field, less each bad entry."""
        counts: Dict[int, int] = {}
        for uid, count in self._field(raw, key, {}, dict).items():
            with self._skip_if_bad(f"{key} {uid!r}"):
                counts[_snowflake(uid)] = _non_negative(_checked(count, int))
        return counts

    def dump(self) -> Any:
        return {
            "system_prompt": self.system_prompt,
            "allowed_user_ids": sorted(self.allowed_user_ids),
            "access_enabled": self.access_enabled,
            "usage_day": self.usage_day,
            "usage_counts": {str(uid): self.usage_counts[uid] for uid in sorted(self.usage_counts)},
            "total_counts": {str(uid): self.total_counts[uid] for uid in sorted(self.total_counts)},
            "total_since": self.total_since,
            "daily_limits": {str(uid): self.daily_limits[uid] for uid in sorted(self.daily_limits)},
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

    def daily_limit_for(self, user_id: int, default_limit: int) -> int:
        """The user's own daily limit if the owner set one, else the default (0 = unlimited, default only)."""
        return self.daily_limits.get(user_id) or default_limit

    def usage_today(self) -> Dict[int, int]:
        """Each user's /ask calls today (UTC); empty when the saved counts are from an earlier day."""
        return dict(self.usage_counts) if self.usage_day == _today() else {}

    def use_daily_quota(self, user_id: int, default_limit: int) -> bool:
        """Count one /ask call of this user against today's (UTC) limit and in their total. False (nothing counted) if
        their limit is reached."""
        today = _today()
        if self.usage_day != today:
            self.usage_day, self.usage_counts = today, {}
        limit = self.daily_limit_for(user_id, default_limit)
        used = self.usage_counts.get(user_id, 0)
        if limit and used >= limit:
            return False
        self.usage_counts[user_id] = used + 1
        self.total_counts[user_id] = self.total_counts.get(user_id, 0) + 1
        self.total_since = self.total_since or today
        self.save()
        return True

    def give_back_daily_quota(self, user_id: int, day: str) -> None:
        """Undo one use_daily_quota of this user made on `day` (a usage_day value), e.g. for a call that failed.
        Once the day has changed only their total is corrected: the daily counters were reset then."""
        changed = self._take_one(self.total_counts, user_id)
        if self.usage_day == day:
            changed = self._take_one(self.usage_counts, user_id) or changed
        if changed:
            self.save()

    @staticmethod
    def _take_one(counts: Dict[int, int], user_id: int) -> bool:
        """Lower the user's count by one (an entry at 0 is removed). False if there was nothing to take."""
        used = counts.get(user_id, 0)
        if used < 1:
            return False
        if used == 1:
            del counts[user_id]
        else:
            counts[user_id] = used - 1
        return True

    def set_daily_limit(self, user_id: int, limit: int) -> bool:
        """Give the user their own daily limit (0 removes it, so the default applies). False if nothing changed."""
        if limit <= 0:
            if user_id not in self.daily_limits:
                return False
            del self.daily_limits[user_id]
        elif self.daily_limits.get(user_id) == limit:
            return False
        else:
            self.daily_limits[user_id] = limit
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
        """Remove the user from the list, with their permission, prompt and daily limit. False if they weren't on it."""
        was_listed = user_id in self.allowed_user_ids
        changed = (was_listed or user_id in self.system_user_ids or user_id in self.user_system_prompts
                   or user_id in self.daily_limits)
        self.allowed_user_ids.discard(user_id)
        self.daily_limits.pop(user_id, None)
        self.system_user_ids.discard(user_id)
        self.user_system_prompts.pop(user_id, None)
        if changed:
            self.save()
        return was_listed
