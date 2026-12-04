"""STUB (kickoff): re-exports from translatebot._legacy. Task 1 replaces this file with the real code."""
from translatebot._legacy import (  # noqa: F401
    SKIP_SENTINEL,
    _LANGUAGE_CODE,
    _RULE_CONTEXT,
    _RULE_FAITHFUL,
    _RULE_NOTE,
    _RULE_UNTRUSTED,
    BATCH_PROMPT,
    SINGLE_PROMPT,
    PERSONALITY_SETTING,
    GLOSSARY_SETTING,
    DEFAULT_ASK_SYSTEM_PROMPT,
    render_prompt,
)

__all__ = ['SKIP_SENTINEL', '_LANGUAGE_CODE', '_RULE_CONTEXT', '_RULE_FAITHFUL', '_RULE_NOTE', '_RULE_UNTRUSTED', 'BATCH_PROMPT', 'SINGLE_PROMPT', 'PERSONALITY_SETTING', 'GLOSSARY_SETTING', 'DEFAULT_ASK_SYSTEM_PROMPT', 'render_prompt']
