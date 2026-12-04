"""STUB (kickoff): re-exports from translatebot._legacy. Task 1 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    _LEGACY_FAILURE_PREFIXES,
    _is_own_message,
    _context_text,
    _context_length,
    _trim_oldest,
    format_context,
    gather_context,
    gather_channel_history,
)

__all__ = ['_LEGACY_FAILURE_PREFIXES', '_is_own_message', '_context_text', '_context_length', '_trim_oldest', 'format_context', 'gather_context', 'gather_channel_history']
