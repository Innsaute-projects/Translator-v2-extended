"""Differential probes for the ST bug hunt (task 11): each records the behaviour a finding describes, so check-scope
shows the day a fix changes it. Pure and deterministic; nothing is written to the shared data dir (saves are stubbed)."""
import types


def _message(author, content):
    return types.SimpleNamespace(id=1, content=content, embeds=[], guild=None,
                                 author=types.SimpleNamespace(id=7, display_name=author, name=author.lower()))


def _cache_oversize(ns):
    """BH-ST-14: an entry bigger than the whole cache."""
    cache = ns("TranslationCache")(max_entries=100, max_chars=100)
    result = ns("TranslationResult")
    for message_id in range(1, 5):
        cache.put(message_id, "a" * 10, "en", result("b" * 10), 0)
    before = len(cache)
    cache.put(99, "x" * 200, "en", result("y" * 200), 0)
    return [before, len(cache), cache.total_chars]


def _trim_budget(ns):
    """BH-ST-13: the trimming budget counts text that format_context then cuts to 500 characters."""
    messages = [_message("Ann", "x" * 2000) for _ in range(3)]
    kept = ns("_trim_oldest")(list(messages), 2400)
    return [len(kept), len(ns("format_context")(messages))]


def _unmute_expired(ns):
    """BH-ST-16: unmute() on a mute that has already run out."""
    store = ns("MuteStore")()
    store.save = lambda: True
    store.mutes[999] = {5: 1.0}
    return [store.unmute(999, 5), store.unmute(999, 5)]


def _key_repr(ns):
    """BH-ST-17: does printing an ApiKey show its secret?"""
    return "sk-secret" in repr(ns("ApiKey")("k", "http://x", "sk-secret", "m"))


def _glossary_unbounded(ns):
    """BH-ST-12: how many 1000-character terms a server may add."""
    store = ns("GlossaryStore")()
    store.save = lambda: True
    return sum(store.add(999, f"{n}-" + "x" * 1000) for n in range(500))


def _mute_huge_duration(ns):
    """BH-ST-9: a 400-digit duration."""
    store = ns("MuteStore")()
    store.save = lambda: True
    try:
        store.mute(999, 5, 10 ** 400)
    except Exception as exc:
        return type(exc).__name__
    return "ok"


PROBES = {
    "translatebot/cache.py:TranslationCache.put[hunt-st]": _cache_oversize,
    "translatebot/context.py:_trim_oldest[hunt-st]": _trim_budget,
    "translatebot/stores/guild.py:MuteStore.unmute[hunt-st]": _unmute_expired,
    "translatebot/api/keys.py:ApiKey.__repr__[hunt-st]": _key_repr,
    "translatebot/stores/guild.py:GlossaryStore.add[hunt-st]": _glossary_unbounded,
    "translatebot/stores/guild.py:MuteStore.mute[hunt-st]": _mute_huge_duration,
}
