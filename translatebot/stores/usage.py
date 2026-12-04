"""STUB (kickoff): re-exports from translatebot._legacy. Task 1 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    _empty_stats,
    StatsStore,
    CommandSyncStore,
    AskConfigStore,
)

__all__ = ['_empty_stats', 'StatsStore', 'CommandSyncStore', 'AskConfigStore']
