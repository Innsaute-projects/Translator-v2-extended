"""GuildConfigStore: each server's setting overrides (data/guild_config.json) and how a server's settings resolve."""

from typing import Any, Dict, List, Optional, Set

from translatebot.config import CHANNEL_SETTINGS, SETTINGS, GuildSettings, cfg, logger
from translatebot.stores.base import JsonStore, _checked, _snowflake

# Settings that no longer exist (DETECTION_SENSITIVITY replaced DETECTION_WORD_MARGIN, which had replaced
# DETECTION_TARGET_CONFIDENCE and that LANGDETECT_CONFIDENCE_THRESHOLD; their scales differ). A server's stored value is dropped on load with one info line
# and no .bad copy; the next save leaves it out of the file.
_RETIRED_SETTINGS = frozenset({
    "LANGDETECT_CONFIDENCE_THRESHOLD", "DETECTION_TARGET_CONFIDENCE", "DETECTION_WORD_MARGIN"})

# The built-in default of each setting, parsed; filled on first use (the defaults never change).
_parsed_defaults: Dict[str, Any] = {}


def _default_value(key: str) -> Any:
    """The built-in default of setting `key`, parsed (cached)."""
    if key not in _parsed_defaults:
        _parsed_defaults[key] = SETTINGS[key].parse_raw(None)
    return _parsed_defaults[key]


class GuildConfigStore(JsonStore):
    """Per-server overrides of the `server` and `guild` scope SETTINGS, plus the `.env` migration flag.

    File: {"migrated_env": bool, "guilds": {"<guild>": {"<SETTING>": "<raw text as typed>"}}}. Values are kept as
    typed (stripped), as .env keeps them, and parsed with the setting's own parser. A key that is unknown, of
    `global` scope or fails to parse is logged and left out, so that server inherits the global value. A missing
    key or guild means "inherit". The file is absent until something is written to it.
    """
    filename = "guild_config.json"

    def load(self, raw: Any) -> None:
        self.migrated_env: bool = self._field(raw, "migrated_env", False, bool)
        self._raw: Dict[int, Dict[str, str]] = {}
        self._parsed: Dict[int, Dict[str, Any]] = {}
        retired = set()
        for gid, entry in self._field(raw, "guilds", {}, dict).items():
            guild_id = None
            with self._skip_if_bad(f"guild {gid!r}"):
                _checked(entry, dict)
                guild_id = _snowflake(gid)
            if guild_id is None:
                continue
            for key, value in entry.items():
                if key in _RETIRED_SETTINGS:
                    retired.add(key)
                    continue
                with self._skip_if_bad(f"guild {gid!r} {key!r}"):
                    self._put(guild_id, key, _checked(value, str))
        if retired:
            logger.info("Dropped the retired setting(s) %s from %s.", ", ".join(sorted(retired)), self.filename)

    def dump(self) -> Any:
        guilds = {
            str(guild_id): {key: values[key] for key in SETTINGS if key in values}
            for guild_id, values in self._raw.items()
        }
        return {"migrated_env": self.migrated_env, "guilds": guilds}

    def _put(self, guild_id: int, key: str, raw: str) -> None:
        """Validate and keep one override in memory; ValueError (with the user-facing reason) if it can't be one."""
        setting = SETTINGS.get(key)
        if setting is None:
            raise ValueError(f"`{key}` is not a setting")
        if setting.scope == "global":
            raise ValueError(f"`{key}` is bot-wide and can't be set per server")
        raw = raw.strip()
        value = setting.parse_raw(raw)
        self._raw.setdefault(guild_id, {})[key] = raw
        self._parsed.setdefault(guild_id, {})[key] = value

    def settings_for(self, guild_id: Optional[int], revision: Optional[Any] = None) -> GuildSettings:
        """A snapshot of the server's effective settings; the global values for None (DMs, bot-wide work).
        `revision` is recorded on the snapshot (see GuildSettings).

        Resolution, per key: a `global`-scope key is always `cfg`'s value. A `guild` key is the server's override,
        else `cfg`'s value (which already holds the built-in default when .env sets nothing). A `server` key is the
        server's override, else the built-in default: its .env value is only input to the one-time migration
        (TranslateBot._migrate_env), never inherited.
        """
        overrides = self._parsed.get(guild_id, {}) if guild_id is not None else {}
        values: Dict[str, Any] = {}
        sources: Dict[str, str] = {}
        for key, setting in SETTINGS.items():
            if setting.scope != "global" and key in overrides:
                values[key], sources[key] = overrides[key], "server"
            elif setting.scope == "server":
                values[key], sources[key] = _default_value(key), "default"
            else:
                value = getattr(cfg, key)
                values[key], sources[key] = value, "default" if value == _default_value(key) else "global"
        return GuildSettings(values, sources, revision)

    @staticmethod
    def env_translations_channel() -> Optional[int]:
        """The .env TRANSLATIONS_CHANNEL_ID the one-time migration hands to its server: set only when .env has
        OUTPUT_MODE=dedicated_channel (`server` keys are otherwise never read from .env)."""
        return cfg.TRANSLATIONS_CHANNEL_ID if cfg.OUTPUT_MODE == "dedicated_channel" else None

    def migrate_env(self, guild_id: Optional[int]) -> None:
        """Finish the one-time .env migration of the `server` keys: server `guild_id`, which owns
        env_translations_channel(), gets OUTPUT_MODE=dedicated_channel and that channel as its overrides (None: the
        channel is gone, nothing migrates). Then `migrated_env` is set and the file saved. The .env lines stay, ignored."""
        channel_id = self.env_translations_channel()
        if channel_id is not None:
            if guild_id is None:
                logger.warning("Migration: translations channel %s not found; no server gets a dedicated channel.",
                               channel_id)
            else:
                self._put(guild_id, "OUTPUT_MODE", "dedicated_channel")
                self._put(guild_id, "TRANSLATIONS_CHANNEL_ID", str(channel_id))
                logger.info("Migration: guild %s keeps translations channel %s.", guild_id, channel_id)
        self.migrated_env = True
        self.save()

    def set(self, guild_id: int, key: str, raw: str) -> None:
        """Override `key` for one server and save. Raises ValueError, changing nothing, if the value is refused."""
        self._put(guild_id, key, raw)
        if self.save():
            logger.info("Guild %s now overrides %s.", guild_id, key)

    def clear(self, guild_id: int, key: str) -> bool:
        """Remove one server override (back to inheriting) and save. False if there was none."""
        values = self._raw.get(guild_id)
        if not values or key not in values:
            return False
        del values[key]
        del self._parsed[guild_id][key]
        if not values:
            del self._raw[guild_id]
            del self._parsed[guild_id]
        if self.save():
            logger.info("Guild %s no longer overrides %s.", guild_id, key)
        return True

    def overrides(self, guild_id: int) -> Dict[str, str]:
        """The server's overrides as typed, in SETTINGS order."""
        values = self._raw.get(guild_id, {})
        return {key: values[key] for key in SETTINGS if key in values}

    def forget_channel(self, guild_id: int, channel_id: int) -> List[str]:
        """Clear the server's own channel settings (CHANNEL_SETTINGS) that name a deleted channel, back to
        inheriting; returns the keys cleared. When that is its translations channel, its own OUTPUT_MODE goes too
        (the server falls back to same_channel, not to a dedicated channel that no longer exists)."""
        values = self._parsed.get(guild_id, {})
        cleared = [key for key in CHANNEL_SETTINGS if values.get(key) == channel_id]
        if "TRANSLATIONS_CHANNEL_ID" in cleared and "OUTPUT_MODE" in values:
            cleared.append("OUTPUT_MODE")
        for key in cleared:
            self.clear(guild_id, key)
        return cleared

    def forget_guild(self, guild_id: int) -> bool:
        """Drop all overrides of a server the bot has left. False if it had none."""
        if guild_id not in self._raw:
            return False
        del self._raw[guild_id]
        del self._parsed[guild_id]
        if self.save():
            logger.info("Guild %s overrides have been deleted.", guild_id)
        return True

    def known_guilds(self) -> Set[int]:
        """Every server this store holds data for."""
        return set(self._raw)
