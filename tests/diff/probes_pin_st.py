"""Differential probes for the ST cleanup (task 7): stores, cache, context, keys. Same contract as probes_core.py.

Everything is deterministic: no clock-dependent value reaches a result (mutes use far-future or None expiries, stats
use the fixture guild that already has `since`).
"""
import types


def _message(author, content="", embeds=()):
    return types.SimpleNamespace(id=1, content=content, embeds=list(embeds), guild=None,
                                 author=types.SimpleNamespace(id=7, display_name=author))


def _cache_run(ns):
    cache = ns("TranslationCache")(max_entries=3, max_chars=40)
    result = ns("TranslationResult")
    log = []
    for message_id, language, text, translation, note in [
            (1, "en", "aaaa", "bbbb", ""), (2, "en", "cc", "dd", "n"), (1, "fr", "aaaa", "ee", ""),
            (3, "en", "x" * 10, "y" * 10, ""), (1, "en", "aaaa", "bbbb2", "")]:
        cache.put(message_id, text, language, result(translation, note=note), 0)
        log.append((len(cache), cache.total_chars))
    log.append([getattr(cache.get(types.SimpleNamespace(id=i, content=t), lang, rev), "translation", None)
                for i, lang, t, rev in [(1, "en", "aaaa", 0), (1, "en", "aaaa", 1), (2, "en", "cc", 0),
                                        (3, "en", "x" * 10, 0), (1, "fr", "edited", 0)]])
    cache.invalidate(1)
    log.append((len(cache), cache.total_chars))
    return log


def _bounded(ns):
    bounded = ns("BoundedDict")(3)
    for key in "abcab":
        bounded.remember(key, key.upper())
    bounded.remember("d")
    return list(bounded.items())


def _keys(ns):
    key = ns("ApiKey")("k", "http://x", "secret", "m", interval=2.5)
    out = [key.ready_at(), key.status()]
    key.finished_at, key.cooldown_until = 100.0, 0.0
    out.append(key.ready_at())
    key.cooldown_until = 500.0
    out.append(key.ready_at())
    key.busy = True
    out.append(key.status())
    key.disabled_reason = "bad"
    out.append(key.status())
    store = ns("ApiKeyStore")()
    out.append(store.next_name())
    out.append([store.get("key1").api_key, store.get("none")])
    store.add(ns("ApiKey")("key3", "u", "s", "m"))
    out.append((store.next_name(), store.dump(), store.remove("key1"), store.remove("key1"), store.dump()))
    return out


def _context_text(ns):
    plain = _message("Ann", "hi there")
    blank = _message("Bob", "")
    return [ns("_context_text")(plain), ns("_context_text")(plain, False), ns("_context_text")(blank),
            ns("_context_length")(plain, True), ns("_context_length")(blank, False)]


def _format_context(ns):
    messages = [_message("Ann", "one\ntwo"), _message("Bob", ""), _message("Cy", "z" * 700)]
    trimmed = ns("_trim_oldest")(list(messages), 520)
    return [ns("format_context")(messages), ns("format_context")(messages, False), ns("format_context")([]),
            [m.author.display_name for m in trimmed], [m.author.display_name for m in ns("_trim_oldest")(list(messages), 0)]]


def _guild_stores(ns):
    out = {}
    auth = ns("GuildAuthStore")()
    out["auth"] = [auth.is_authorized(111), auth.is_authorized(333), auth.is_authorized(None)]
    auth.authorize(333)
    auth.revoke(111)
    auth.revoke(999)
    out["auth.after"] = auth.dump()
    auto = ns("AutoTranslateStore")()
    auto.set_guild(333, False)
    auto.set_channel(333, 5000, True)
    auto.set_channel(111, 3001, False)
    out["auto"] = auto.dump()
    out["auto.enabled"] = [auto.is_enabled(g, c, p) for g, c, p in
                           [(111, 3001, None), (111, 9, 3002), (333, 1, None), (333, 5000, None), (444, 1, 2)]]
    mute = ns("MuteStore")()
    mute.mute(333, 5, None)
    mute.mutes[333][6] = 4102444800.0  # mute(guild, user, seconds) adds time.time(), so set the expiry directly
    out["mute"] = [mute.is_muted(111, 203), mute.is_muted(111, 204), mute.is_muted(333, 5), mute.is_muted(9, 9),
                   mute.active(111), mute.active(333), mute.unmute(333, 5), mute.unmute(333, 5), mute.dump()]
    glossary = ns("GlossaryStore")()
    out["glossary"] = [glossary.add(111, "kirito"), glossary.add(111, "Asuna"), glossary.add(444, "x"),
                       glossary.remove(111, "GG"), glossary.remove(111, "gg"), glossary.terms(111), glossary.dump()]
    notme = ns("NotMeStore")()
    out["notme"] = [notme.toggle(111, 201), notme.toggle(111, 202), notme.set_locked(111, 202, True),
                    notme.set_locked(111, 201, True), notme.set_locked(111, 202, False), notme.set_locked(111, 202, False),
                    notme.is_opted_out(111, 202), notme.is_locked(111, 201), notme.user_ids(111),
                    notme.locked_user_ids(111), notme.dump()]
    return out


def _usage_stores(ns):
    stats = ns("StatsStore")()
    stats.record_translation(111, "ja")
    stats.record_translation(111, "de")
    stats.record_api_call(111)
    stats.record_cache_hit(111)
    out = {"stats": [stats.get(111), stats.get(999), stats.dirty, stats.dump()]}
    stats.save_if_dirty()
    out["stats.saved"] = stats.dirty
    sync = ns("CommandSyncStore")()
    sync.fingerprint = "abc"
    out["sync"] = [sync.dump(), sync.save()]
    ask = ns("AskConfigStore")()
    out["ask"] = [ask.can_use(100), ask.can_use(201), ask.can_use(5), ask.allow(201), ask.allow(202), ask.disallow(201),
                  ask.disallow(201)]
    ask.set_system_prompt("  hi  ")
    ask.set_access_enabled(False)
    out["ask.after"] = [ask.dump(), ask.can_use(202)]
    return out


def _stats_get_copy(ns):
    """CL-ST-4: editing what get() returns must not change the store."""
    stats = ns("StatsStore")()
    stats.get(111)["by_language"]["xx"] = 1
    return [stats.dump(), stats.dirty]


def _notme_unlock_unknown_guild(ns):
    """CL-ST-5: a no-op unlock in a guild with no lock list must not leave an empty entry."""
    notme = ns("NotMeStore")()
    result = notme.set_locked(999, 5, False)
    notme.toggle(111, 205)  # any save writes the whole file
    return [result, notme.dump()]


PROBES = {
    "translatebot/cache.py:TranslationCache[pin-st]": _cache_run,
    "translatebot/cache.py:BoundedDict[pin-st]": _bounded,
    "translatebot/api/keys.py:ApiKey+ApiKeyStore[pin-st]": _keys,
    "translatebot/context.py:_context_text[pin-st]": _context_text,
    "translatebot/context.py:format_context[pin-st]": _format_context,
    "translatebot/stores/guild.py:*[pin-st]": _guild_stores,
    "translatebot/stores/usage.py:*[pin-st]": _usage_stores,
    # Last: probes that save to the shared data files must not feed the ones above (the data dir is shared in order).
    "translatebot/stores/usage.py:StatsStore.get[pin-st]": _stats_get_copy,
    "translatebot/stores/guild.py:NotMeStore.set_locked[pin-st]": _notme_unlock_unknown_guild,
}
