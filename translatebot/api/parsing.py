"""STUB (kickoff): re-exports from translatebot._legacy. Task 2 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    ITEM_OVERHEAD_CHARS,
    DEFAULT_KEY_INTERVAL,
    ERROR_COOLDOWN,
    RATE_LIMIT_COOLDOWN,
    MAX_RATE_LIMIT_COOLDOWN,
    MAX_COOLDOWN_WAIT,
    TranslationItem,
    _prompt_budget,
    batch_budget,
    fit_to_budget,
    APIError,
    _retry_after,
    _is_skip,
    _extract_json,
    _extract_entries,
    _result_from_entry,
    _is_whole_skip,
    _parse_batch,
    _log_request_failure,
)

__all__ = ['ITEM_OVERHEAD_CHARS', 'DEFAULT_KEY_INTERVAL', 'ERROR_COOLDOWN', 'RATE_LIMIT_COOLDOWN', 'MAX_RATE_LIMIT_COOLDOWN', 'MAX_COOLDOWN_WAIT', 'TranslationItem', '_prompt_budget', 'batch_budget', 'fit_to_budget', 'APIError', '_retry_after', '_is_skip', '_extract_json', '_extract_entries', '_result_from_entry', '_is_whole_skip', '_parse_batch', '_log_request_failure']
