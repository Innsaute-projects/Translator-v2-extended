"""STUB (kickoff): re-exports from translatebot._legacy. Task 3 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    is_owner,
    is_admin,
    _require,
    _require_guild,
    _require_activated,
    _require_admin,
    _require_owner,
    _require_ask_access,
    _guild_id,
    _on_demand_note,
    _NO_ACCESS,
    _readable_channel,
    _can_read,
    _fetch_linked_message,
)

__all__ = ['is_owner', 'is_admin', '_require', '_require_guild', '_require_activated', '_require_admin', '_require_owner', '_require_ask_access', '_guild_id', '_on_demand_note', '_NO_ACCESS', '_readable_channel', '_can_read', '_fetch_linked_message']
