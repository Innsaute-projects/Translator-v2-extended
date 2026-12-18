"""Per-guild stores: auth, auto-translate, mute and glossary."""

import time
from typing import Any, Dict, List, Optional, Set, Tuple

from translatebot.config import GLOSSARY_MAX_TERM_CHARS, GLOSSARY_MAX_TERMS, logger
from translatebot.stores.base import JsonStore, _checked, _snowflake


class GuildAuthStore(JsonStore):
    """The servers the bot is activated in (/password)."""
    filename = "authorized_servers.json"

    def load(self, raw: Any) -> None:
        self.guild_ids: Set[int] = self._id_set(raw, "authorized_guild_ids")

    def dump(self) -> Any:
        return {"authorized_guild_ids": sorted(self.guild_ids)}

    def is_authorized(self, guild_id: Optional[int]) -> bool:
        """False for no guild (a DM) as well as for unknown guilds."""
        return guild_id in self.guild_ids

    def authorize(self, guild_id: int) -> None:
        """Activate the bot in a server. Logged as authorized only once it is saved (else see `unsaved`)."""
        self.guild_ids.add(guild_id)
        if self.save():
            logger.info("Guild %s has been authorized.", guild_id)

    def revoke(self, guild_id: int) -> bool:
        """Take the bot's activation away from a server. False (nothing changes) if it had none."""
        if guild_id not in self.guild_ids:
            return False
        self.guild_ids.discard(guild_id)
        if self.save():
            logger.info("Guild %s authorization has been revoked.", guild_id)
        return True

    def forget_guild(self, guild_id: int) -> bool:
        """Drop everything kept for a server the bot has left: its activation. False if there was none."""
        return self.revoke(guild_id)

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self.guild_ids)


class MissingGuildStore(JsonStore):
    """guild -> time.time() when a server with stored data was first found missing from the bot's server list.

    Only bot/forget.py uses it: a server's data is deleted once it has been missing long enough (see there)."""
    filename = "missing_guilds.json"

    def load(self, raw: Any) -> None:
        self.since: Dict[int, float] = {}
        for gid, when in raw.items():
            with self._skip_if_bad(f"guild {gid!r}"):
                self.since[_snowflake(gid)] = float(_checked(when, int, float))

    def dump(self) -> Any:
        return {str(gid): when for gid, when in self.since.items()}

    def mark(self, guild_id: int, now: float) -> None:
        """Record the server as missing since `now` (keeps an earlier record)."""
        if guild_id not in self.since:
            self.since[guild_id] = now
            self.save()

    def unmark(self, guild_id: int) -> None:
        """The server is back (or its data is gone): forget that it was missing."""
        if self.since.pop(guild_id, None) is not None:
            self.save()


class AutoTranslateStore(JsonStore):
    """Per-guild on/off (default on), with per-channel overrides and the channels excluded from the shared translations channel."""
    filename = "auto_translate.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, dict] = {}
        for gid, entry in raw.items():
            guild_id = None
            with self._skip_if_bad(f"guild {gid!r}"):
                _checked(entry, dict)
                guild_id = _snowflake(gid)
            if guild_id is None:
                continue
            # A bad setting falls back to its default on its own; the guild's other settings stay.
            enabled = self._field(entry, "enabled", True, bool, what=f"guild {gid!r} enabled")
            channels: Dict[int, bool] = {}
            for cid, channel_enabled in self._field(entry, "channels", {}, dict, what=f"guild {gid!r} channels").items():
                with self._skip_if_bad(f"guild {gid!r} channel {cid!r}"):
                    channels[_snowflake(cid)] = _checked(channel_enabled, bool)
            # Each bad excluded ID is dropped alone: the other exclusions and the guild's settings stay.
            self.guilds[guild_id] = {"enabled": enabled, "channels": channels, "excluded": self._id_set(entry, "excluded")}

    def dump(self) -> Any:
        return {
            str(gid): {
                "enabled": entry["enabled"],
                "channels": {str(cid): enabled for cid, enabled in entry["channels"].items()},
                "excluded": sorted(entry["excluded"]),
            }
            for gid, entry in self.guilds.items()
        }

    def is_enabled(self, guild_id: int, channel_id: int, parent_id: Optional[int] = None) -> bool:
        """A channel's own override wins, then its parent's (for threads), then the server setting."""
        entry = self.guilds.get(guild_id)
        if entry is None:
            return True
        for cid in (channel_id, parent_id):
            if cid in entry["channels"]:
                return entry["channels"][cid]
        return entry["enabled"]

    def settings(self, guild_id: int) -> Tuple[bool, List[Tuple[int, bool]]]:
        """(the server setting, [(channel id, its override)] sorted by channel id), for display."""
        entry = self.guilds.get(guild_id, {"enabled": True, "channels": {}})
        return entry["enabled"], sorted(entry["channels"].items())

    def is_excluded(self, guild_id: int, channel_id: int, parent_id: Optional[int] = None) -> bool:
        """True when the channel, or the parent channel of a thread, is excluded from the shared translations channel."""
        excluded = self.guilds.get(guild_id, {}).get("excluded", ())
        return channel_id in excluded or (parent_id is not None and parent_id in excluded)

    def excluded_channels(self, guild_id: int) -> List[int]:
        """The guild's excluded channel IDs, sorted, for display."""
        return sorted(self.guilds.get(guild_id, {}).get("excluded", ()))

    def _entry(self, guild_id: int) -> dict:
        """The guild's settings, created (on, no overrides) when it has none yet."""
        return self.guilds.setdefault(guild_id, {"enabled": True, "channels": {}, "excluded": set()})

    def set_guild(self, guild_id: int, enabled: bool) -> None:
        """Turn auto-translation on or off for the whole server; channel overrides stay."""
        self._entry(guild_id)["enabled"] = enabled
        self.save()

    def set_channel(self, guild_id: int, channel_id: int, enabled: bool) -> None:
        """Override the server setting for one channel (or thread)."""
        self._entry(guild_id)["channels"][channel_id] = enabled
        self.save()

    def clear_channel(self, guild_id: int, channel_id: int) -> bool:
        """Drop one channel's (or thread's) override so it follows the server setting again. False if it had none."""
        entry = self.guilds.get(guild_id)
        if entry is None or channel_id not in entry["channels"]:
            return False
        del entry["channels"][channel_id]
        self.save()
        return True

    def forget_channel(self, guild_id: int, channel_id: int) -> bool:
        """Drop a deleted channel's (or thread's) override and its exclusion. False if it had neither."""
        entry = self.guilds.get(guild_id)
        if entry is None or not (channel_id in entry["channels"] or channel_id in entry["excluded"]):
            return False
        entry["channels"].pop(channel_id, None)
        entry["excluded"].discard(channel_id)
        self.save()
        return True

    def forget_guild(self, guild_id: int) -> bool:
        """Drop everything kept for a server the bot has left. False if there was nothing."""
        if self.guilds.pop(guild_id, None) is None:
            return False
        self.save()
        return True

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self.guilds)

    def set_excluded(self, guild_id: int, channel_id: int, excluded: bool) -> None:
        """Exclude a channel from (or return it to) the shared translations channel; its threads follow it."""
        entry = self._entry(guild_id)
        if excluded:
            entry["excluded"].add(channel_id)
        else:
            entry["excluded"].discard(channel_id)
        self.save()


class MuteStore(JsonStore):
    """guild -> user -> expiry timestamp (None = indefinite). Expired mutes are dropped on read."""
    filename = "translate_mute.json"

    def load(self, raw: Any) -> None:
        self.mutes: Dict[int, Dict[int, Optional[float]]] = {}
        for gid, users in raw.items():
            with self._skip_if_bad(f"guild {gid!r}"):
                guild_id = _snowflake(gid)
                mutes: Dict[int, Optional[float]] = {}
                for uid, expiry in _checked(users, dict).items():
                    with self._skip_if_bad(f"guild {gid!r} user {uid!r}"):
                        mutes[_snowflake(uid)] = _checked(expiry, int, float, type(None))
                self.mutes[guild_id] = mutes

    def dump(self) -> Any:
        return {str(gid): {str(uid): expiry for uid, expiry in users.items()} for gid, users in self.mutes.items()}

    def is_muted(self, guild_id: int, user_id: int) -> bool:
        """True while the mute lasts. An expired mute is deleted (and saved) here, so this isn't read-only."""
        users = self.mutes.get(guild_id, {})
        if user_id not in users:
            return False
        expiry = users[user_id]
        if expiry is None or expiry > time.time():
            return True
        del users[user_id]
        self.save()
        return False

    def mute(self, guild_id: int, user_id: int, duration_seconds: Optional[float]) -> None:
        """Mute for `duration_seconds`, or indefinitely if None. Muting again replaces the old expiry."""
        expiry = None if duration_seconds is None else time.time() + duration_seconds
        self.mutes.setdefault(guild_id, {})[user_id] = expiry
        self.save()

    def unmute(self, guild_id: int, user_id: int) -> bool:
        """False if the user wasn't muted (a mute that had already run out counts as none)."""
        if not self.is_muted(guild_id, user_id):
            return False
        del self.mutes[guild_id][user_id]
        self.save()
        return True

    def drop_expired(self) -> int:
        """Delete every mute that has run out (is_muted only deletes the ones it is asked about) and save once.
        Returns how many went."""
        now = time.time()
        expired = [(guild_id, user_id) for guild_id, users in self.mutes.items()
                   for user_id, expiry in users.items() if expiry is not None and expiry <= now]
        for guild_id, user_id in expired:
            del self.mutes[guild_id][user_id]
        if expired:
            self.save()
        return len(expired)

    def forget_guild(self, guild_id: int) -> bool:
        """Drop every mute of a server the bot has left. False if there was nothing."""
        if self.mutes.pop(guild_id, None) is None:
            return False
        self.save()
        return True

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self.mutes)

    def active(self, guild_id: int) -> List[Tuple[int, Optional[float]]]:
        """(user_id, expiry or None) for every unexpired mute."""
        users = self.mutes.get(guild_id, {})
        # Iterate over a copy: is_muted() deletes expired entries from `users` as it goes.
        return sorted((uid, expiry) for uid, expiry in list(users.items()) if self.is_muted(guild_id, uid))


class GlossaryStore(JsonStore):
    """Per-guild glossary terms that are passed to the model with every translation."""
    filename = "glossary.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, List[str]] = {}
        for gid, terms in raw.items():
            with self._skip_if_bad(f"guild {gid!r}"):
                guild_id = _snowflake(gid)
                kept: List[str] = []
                for term in _checked(terms, list):
                    with self._skip_if_bad(f"guild {gid!r} term {term!r}"):
                        kept.append(_checked(term, str))
                self.guilds[guild_id] = kept

    def dump(self) -> Any:
        return {str(gid): terms for gid, terms in self.guilds.items()}

    def terms(self, guild_id: int) -> List[str]:
        """A copy of the guild's terms, so callers can't change the stored list."""
        return list(self.guilds.get(guild_id, []))

    def _find(self, guild_id: int, term: str) -> Optional[str]:
        """The stored spelling of `term` (compared ignoring case), or None."""
        return next((known for known in self.guilds.get(guild_id, []) if known.lower() == term.lower()), None)

    def refusal(self, guild_id: int, term: str) -> Optional[str]:
        """Why `add` would refuse the term: "duplicate", "too_long" or "full"; None if it can be added.

        The caps only stop new terms: a glossary that is already over them is kept as loaded.
        """
        if self._find(guild_id, term) is not None:
            return "duplicate"
        if len(term) > GLOSSARY_MAX_TERM_CHARS:
            return "too_long"
        if len(self.guilds.get(guild_id, [])) >= GLOSSARY_MAX_TERMS:
            return "full"
        return None

    def add(self, guild_id: int, term: str) -> bool:
        """False if the term is refused (see `refusal`): already there (ignoring case), too long, or the glossary is full."""
        if self.refusal(guild_id, term) is not None:
            return False
        self.guilds.setdefault(guild_id, []).append(term)
        self.save()
        return True

    def remove(self, guild_id: int, term: str) -> bool:
        """Remove the term, ignoring case. False if it wasn't there."""
        existing = self._find(guild_id, term)
        if existing is None:
            return False
        self.guilds[guild_id].remove(existing)
        self.save()
        return True

    def forget_guild(self, guild_id: int) -> bool:
        """Drop the glossary of a server the bot has left. False if there was none."""
        if self.guilds.pop(guild_id, None) is None:
            return False
        self.save()
        return True

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self.guilds)
