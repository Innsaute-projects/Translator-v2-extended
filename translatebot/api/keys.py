"""STUB (kickoff): re-exports from translatebot._legacy. Task 2 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    _PERSISTED_KEY_FIELDS,
    ApiKey,
    normalize_endpoint,
    ApiKeyStore,
)

__all__ = ['_PERSISTED_KEY_FIELDS', 'ApiKey', 'normalize_endpoint', 'ApiKeyStore']
