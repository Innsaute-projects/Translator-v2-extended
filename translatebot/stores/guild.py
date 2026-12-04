"""STUB (kickoff): re-exports from translatebot._legacy. Task 1 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    GuildAuthStore,
    AutoTranslateStore,
    MuteStore,
    GlossaryStore,
    NotMeStore,
)

__all__ = ['GuildAuthStore', 'AutoTranslateStore', 'MuteStore', 'GlossaryStore', 'NotMeStore']
