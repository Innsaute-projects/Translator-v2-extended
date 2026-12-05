"""Per-guild stores: auth, auto-translate, mute, glossary and not-me."""

import time
from typing import Any, Dict, List, Optional, Set, Tuple

from translatebot.config import logger
from translatebot.stores.base import JsonStore


class GuildAuthStore(JsonStore):
    """The servers the bot is activated in (/password)."""
    filename = "authorized_servers.json"

    def load(self, raw: Any) -> None:
        self.guild_ids: Set[int] = {int(gid) for gid in raw.get("authorized_guild_ids", [])}

    def dump(self) -> Any:
        return {"authorized_guild_ids": sorted(self.guild_ids)}

    def is_authorized(self, guild_id: Optional[int]) -> bool:
        """False for no guild (a DM) as well as for unknown guilds."""
        return guild_id in self.guild_ids

    def authorize(self, guild_id: int) -> None:
        self.guild_ids.add(guild_id)
        self.save()
        logger.info("Guild %s has been authorized.", guild_id)

    def revoke(self, guild_id: int) -> None:
        if guild_id in self.guild_ids:
            self.guild_ids.discard(guild_id)
            self.save()
            logger.info("Guild %s authorization has been revoked.", guild_id)


class AutoTranslateStore(JsonStore):
    """Per-guild on/off (default on), with per-channel overrides."""
    filename = "auto_translate.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, dict] = {
            int(gid): {
                "enabled": entry.get("enabled", True),
                "channels": {int(cid): enabled for cid, enabled in entry.get("channels", {}).items()},
            }
            for gid, entry in raw.items()
        }

    def dump(self) -> Any:
        return {
            str(gid): {
                "enabled": entry["enabled"],
                "channels": {str(cid): enabled for cid, enabled in entry["channels"].items()},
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

    def _entry(self, guild_id: int) -> dict:
        """The guild's settings, created (on, no overrides) when it has none yet."""
        return self.guilds.setdefault(guild_id, {"enabled": True, "channels": {}})

    def set_guild(self, guild_id: int, enabled: bool) -> None:
        """Turn auto-translation on or off for the whole server; channel overrides stay."""
        self._entry(guild_id)["enabled"] = enabled
        self.save()

    def set_channel(self, guild_id: int, channel_id: int, enabled: bool) -> None:
        """Override the server setting for one channel (or thread)."""
        self._entry(guild_id)["channels"][channel_id] = enabled
        self.save()


class MuteStore(JsonStore):
    """guild -> user -> expiry timestamp (None = indefinite). Expired mutes are dropped on read."""
    filename = "translate_mute.json"

    def load(self, raw: Any) -> None:
        self.mutes: Dict[int, Dict[int, Optional[float]]] = {
            int(gid): {int(uid): expiry for uid, expiry in users.items()} for gid, users in raw.items()
        }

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
        """False if the user wasn't muted."""
        users = self.mutes.get(guild_id, {})
        if user_id not in users:
            return False
        del users[user_id]
        self.save()
        return True

    def active(self, guild_id: int) -> List[Tuple[int, Optional[float]]]:
        """(user_id, expiry or None) for every unexpired mute."""
        users = self.mutes.get(guild_id, {})
        # Iterate over a copy: is_muted() deletes expired entries from `users` as it goes.
        return sorted((uid, expiry) for uid, expiry in list(users.items()) if self.is_muted(guild_id, uid))


class GlossaryStore(JsonStore):
    """Per-guild glossary terms that are passed to the model with every translation."""
    filename = "glossary.json"

    def load(self, raw: Any) -> None:
        self.guilds: Dict[int, List[str]] = {int(gid): list(terms) for gid, terms in raw.items()}

    def dump(self) -> Any:
        return {str(gid): terms for gid, terms in self.guilds.items()}

    def terms(self, guild_id: int) -> List[str]:
        """A copy of the guild's terms, so callers can't change the stored list."""
        return list(self.guilds.get(guild_id, []))

    def _find(self, guild_id: int, term: str) -> Optional[str]:
        """The stored spelling of `term` (compared ignoring case), or None."""
        return next((known for known in self.guilds.get(guild_id, []) if known.lower() == term.lower()), None)

    def add(self, guild_id: int, term: str) -> bool:
        """False if the term (ignoring case) is already there."""
        if self._find(guild_id, term) is not None:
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


class NotMeStore(JsonStore):
    """Users who opted out of auto-translation with /notme, and users an admin locked in."""
    filename = "notme.json"

    def load(self, raw: Any) -> None:
        self.opted_out: Dict[int, Set[int]] = {int(gid): set(uids) for gid, uids in raw.get("opted_out", {}).items()}
        self.locked: Dict[int, Set[int]] = {int(gid): set(uids) for gid, uids in raw.get("locked_users", {}).items()}

    def dump(self) -> Any:
        return {
            "opted_out": {str(gid): sorted(uids) for gid, uids in self.opted_out.items()},
            "locked_users": {str(gid): sorted(uids) for gid, uids in self.locked.items()},
        }

    def is_opted_out(self, guild_id: int, user_id: int) -> bool:
        """True if the user turned their own auto-translation off with /notme."""
        return user_id in self.opted_out.get(guild_id, set())

    def is_locked(self, guild_id: int, user_id: int) -> bool:
        """True if an admin forced auto-translation on for this user."""
        return user_id in self.locked.get(guild_id, set())

    def toggle(self, guild_id: int, user_id: int) -> bool:
        """Returns True if the user is now opted out."""
        users = self.opted_out.setdefault(guild_id, set())
        now_opted_out = user_id not in users
        if now_opted_out:
            users.add(user_id)
        else:
            users.discard(user_id)
        self.save()
        return now_opted_out

    def set_locked(self, guild_id: int, user_id: int, locked: bool) -> bool:
        """Lock a user into auto-translation (clearing their opt-out) or unlock them. Returns True if anything changed."""
        if locked == (user_id in self.locked.get(guild_id, set())):
            return False
        if locked:
            self.locked.setdefault(guild_id, set()).add(user_id)
            self.opted_out.get(guild_id, set()).discard(user_id)
        else:
            self.locked[guild_id].discard(user_id)
        self.save()
        return True

    def user_ids(self, guild_id: int) -> List[int]:
        """The opted-out users, sorted."""
        return sorted(self.opted_out.get(guild_id, set()))

    def locked_user_ids(self, guild_id: int) -> List[int]:
        """The locked users, sorted."""
        return sorted(self.locked.get(guild_id, set()))
