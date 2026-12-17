"""Differential probes for the BT cleanup (task 8): bot/embeds.py, bot/batching.py, bot/core.py, api/client.py.

Everything here is offline and clock-free: Discord objects are plain stand-ins, the model call
(TranslationAPIClient.complete) is replaced by a scripted coroutine, and cooldowns are reported rounded.
"""
import asyncio
import datetime
import time
from types import SimpleNamespace

import discord
from diff import sigcompat

CREATED = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)


class _Channel:
    def __init__(self, id, guild_id=111, fail=None):
        self.id, self.name, self.parent_id, self.fail = id, f"ch{id}", None, fail
        self.guild = SimpleNamespace(id=guild_id)
        self.sent = []

    async def send(self, embed=None, **kwargs):
        if self.fail:
            raise self.fail
        self.sent.append(embed.to_dict())
        return SimpleNamespace(id=9000 + len(self.sent), channel=self)


class _Interaction:
    def __init__(self, log):
        async def send(**kwargs):
            log.append({k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in kwargs.items()})
        self.followup = SimpleNamespace(send=send)


def _message(id, content="Hallo zusammen", channel=None, guild_id=111, author_bot=False, author_id=206):
    channel = channel or _Channel(3001, guild_id)
    author = SimpleNamespace(id=author_id, bot=author_bot, display_name="Frieda",
                             display_avatar=SimpleNamespace(url="https://cdn.example/a.png"))
    return SimpleNamespace(id=id, content=content, channel=channel, guild=SimpleNamespace(id=guild_id), author=author,
                           created_at=CREATED, jump_url=f"https://discord.com/channels/{guild_id}/{channel.id}/{id}")


def _embeds(ns):
    embed, result = ns("translation_embed"), ns("TranslationResult")
    message = _message(1)
    return [
        embed(result("Hello", source_language="de"), "Hallo", "en", message).to_dict(),
        embed(result("Hi", source_language="de", note="n" * 1500, answer="a"), "o" * 2000, "fr", message,
              badge="✏️ 🔦 ", footer="foot").to_dict(),
        embed(result("t" * 5000, source_language="ja", answer="ans"), "x", "en").to_dict(),
        embed(result("", source_language=""), "", "en", None, badge="ignored").to_dict(),
    ]


def _absorb(ns):
    pending = ns("PendingMessage")
    out = []
    for a_forced, a_public, b_forced, b_public, b_updated in [
            (True, False, False, False, False), (True, False, True, True, False), (False, False, True, False, True),
            (True, True, True, False, False), (False, True, False, False, True)]:
        a = pending("m1", "de", forced=a_forced, public=a_public, interactions=["i1"], requested_by="A")
        b = pending("m2", "fr", forced=b_forced, public=b_public, updated=b_updated, interactions=["i2"], requested_by="B")
        a.absorb(b)
        out.append((a.message, a.detected_language, a.forced, a.public, a.updated, a.interactions, a.requested_by,
                    a.posts_publicly))
    return out


def _client(ns, keys, replies, seen):
    """A TranslationAPIClient over `keys` whose complete() answers from `replies` (str, or an exception to raise)."""
    store = SimpleNamespace(keys=keys)
    alerts = []

    async def on_alert(text):
        alerts.append(text)
    client = ns("TranslationAPIClient")(store, on_alert)
    script = list(replies)

    async def complete(messages, temperature, key=None):
        seen.append((messages, temperature, getattr(key, "name", key)))
        reply = script.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply
    client.complete = complete
    client.alerts = alerts
    return client


def _chat(ns):
    seen, out = [], []
    history = [{"role": "user", "content": "a" * 6000}, {"role": "assistant", "content": "b" * 9000},
               {"role": "user", "content": "c" * 4000}, {"role": "assistant", "content": "d" * 3000}]
    replies = ["  fine  ", "", asyncio.TimeoutError(), ns("APIError")("HTTP 500", 500), ValueError("bad"), "ok"]
    client = _client(ns, [], replies, seen)
    for prompt, system in [("q", "s"), ("q", "s" * 19000), ("q", "s"), ("q", "s"), ("q", "s"), ("p" * 20000, "s")]:
        out.append(ns.run(client.chat(prompt, system, history)))
    out.append([[(m["role"], len(m["content"])) for m in messages] + [temperature] for messages, temperature, _ in seen])
    return out


BATCH_REPLIES = [
    '{"translations": [{"id": 0, "translation": "Hello", "source_language": "fr"}, {"id": 1, "translation": "Hi", "source_language": "es"}]}',
    "SKIP",
    "not json",
]


def _translate_batch(ns):
    item = ns("TranslationItem")
    seen = []
    client = _client(ns, [], BATCH_REPLIES + [RuntimeError("down")], seen)
    items = [item("Bonjour", "ctx a"), item("Hola" * 3000, "ctx b" * 2000)]
    out = []
    for terms in (None, ["Kirito"], None, None):
        results = ns.run(client.translate_batch(items, "en", terms, key="claimed", **sigcompat.personality(ns, client.translate_batch)))
        out.append([(r.translation, r.source_language, r.skipped, r.failed) for r in results])
    out.append([(m[0]["content"], m[1]["content"], t, k) for m, t, k in seen])
    return out


def _translate_single(ns):
    seen = []
    replies = ['{"translation": "Hi", "source_language": "de", "note": "n", "answer": "a"}', "SKIP",
               '[1, {"translation": "Yo", "source_language": "de"}]', "[1, 2]", "garbage",
               '{"translation": "", "source_language": "de"}', ns("APIError")("HTTP 401", 401)]
    client = _client(ns, [], replies, seen)
    out = []
    for text, context, query in [("Hallo", "", ""), ("Hello", "c", "q"), ("Hallo", "", "q" * 600), ("x", "", ""),
                                 ("x", "", ""), ("Hallo", "c" * 30000, ""), ("x", "", "")]:
        r = ns.run(client.translate_single(text, "en", ["GG"], context=context, query=query,
                                           **sigcompat.personality(ns, client.translate_single)))
        out.append((r.translation, r.source_language, r.note, r.answer, r.skipped, r.failed))
    out.append([(m[0]["content"], m[1]["content"], t, k) for m, t, k in seen])
    return out


def _key(ns, name, **fields):
    return ns("ApiKey")(name, "http://127.0.0.1:9/v1/chat/completions", "k", "m", **fields)


def _record_failure(ns):
    api_error = ns("APIError")
    key = _key(ns, "a")
    client = _client(ns, [key], [], [])
    out = []
    errors = [api_error("HTTP 429", 429, None)] * 5 + [api_error("HTTP 429", 429, 2000.0), api_error("HTTP 500", 500),
                                                        asyncio.TimeoutError(), ValueError("v" * 300),
                                                        api_error("HTTP 403", 403), api_error("HTTP 401", 401)]
    for error in errors:
        ns.run(client._record_failure(key, error))
        out.append((key.strikes, key.failures, key.alerted, key.last_error, key.disabled_reason,
                    round(key.cooldown_until - time.monotonic()) if key.cooldown_until else 0))
    out.append(client.alerts)
    return out


def _acquire(ns):
    out = []
    now = time.monotonic()
    for keys, tried in [
            ([], ()),
            ([("a", {"disabled_reason": "HTTP 401"})], ()),
            ([("a", {})], ("a",)),
            ([("a", {"cooldown_until": now + 1000})], ()),
            ([("a", {"cooldown_until": now + 1000}), ("b", {"busy": True})], ()),
            ([("a", {"finished_at": now, "interval": 0.0}), ("b", {"finished_at": now - 100, "interval": 0.0})], ()),
            ([("a", {}), ("b", {})], ("a",)),
    ]:
        client = _client(ns, [_key(ns, name, **fields) for name, fields in keys], [], [])

        async def claim():
            try:
                return await asyncio.wait_for(client.acquire(tried), 0.2)
            except asyncio.TimeoutError:
                return "waits"
        claimed = ns.run(claim())
        out.append((getattr(claimed, "name", claimed), [k.busy for k in client.keys.keys]))
    return out


def _take_packed(ns):
    bot = ns.build_bot()
    item = ns("TranslationItem")
    entries = [(SimpleNamespace(message=_message(i, guild_id=g)), item(text, ctx)) for i, (g, text, ctx) in enumerate([
        (111, "a" * 10, ""), (222, "b", ""), (111, "c" * 18000, "x"), (111, "d" * 50, "ctx"), (222, "e", ""),
        (111, "f", "")])]
    out = []
    while bot._queue or not out:
        if not bot._queue:
            bot._queue = list(entries)
        taken = bot._take_packed()
        out.append(([e[0].message.id for e in taken], [e[0].message.id for e in bot._queue]))
    return out


def _auto_applies(ns):
    bot = ns.build_bot()
    cases = [
        _message(1), _message(2, content="   "), _message(3, author_bot=True), _message(4, author_id=203),
        _message(5, author_id=201), _message(6, channel=_Channel(3002)), _message(7, guild_id=333, channel=_Channel(5000, 333)),
        _message(8, guild_id=222, channel=_Channel(4001, 222)), _message(9, guild_id=222, channel=_Channel(4000, 222)),
    ]
    no_guild = _message(10)
    no_guild.guild = None
    return [bot._auto_translate_applies(m) for m in cases + [no_guild]]


def _post_translations(ns):
    """_post_translations in same_channel mode: posted, failed, skipped, forced-private, reaction, deleted, edited."""
    bot = ns.build_bot()
    result, item, pending = ns("TranslationResult"), ns("TranslationItem"), ns("PendingMessage")
    followups = []
    channel = _Channel(3001)
    entries, results = [], []
    for i, (res, kwargs) in enumerate([
            (result("Hello", source_language="de"), {}),
            (result("", failed=True), {"interactions": [_Interaction(followups)]}),
            (result("Hallo zusammen", skipped=True), {"interactions": [_Interaction(followups)]}),
            (result("Private", source_language="de"), {"forced": True, "interactions": [_Interaction(followups)]}),
            (result("Reacted", source_language="de", note="n"), {"forced": True, "public": True, "requested_by": "Mod"}),
            (result("Updated", source_language="fr"), {"updated": True}),
            (result("Gone", source_language="de"), {"interactions": [_Interaction(followups)]}),
    ]):
        entries.append((pending(_message(100 + i, channel=channel), "de", **kwargs), item("Hallo zusammen")))
        results.append(res)
    bot._deleted.remember(106)
    edited = pending(_message(107, content="changed", channel=channel), "de")
    entries.append((edited, item("Hallo zusammen")))
    results.append(result("Stale", source_language="de"))
    forbidden_channel = _Channel(3002, fail=discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"),
                                                              "Missing Permissions"))
    entries.append((pending(_message(108, channel=forbidden_channel), "de"), item("Hallo zusammen")))
    results.append(result("Nope", source_language="de"))

    async def run():
        await bot._post_translations(entries, results)
        batches = sorted(bot._batches)
        for batch in bot._batches.values():
            if batch.task:
                batch.task.cancel()
        return batches
    batches = ns.run(run())
    return {
        "public": channel.sent,
        "followups": followups,
        "posts": {k: bot._posts.get(k) for k in range(100, 109)},
        "translated": [k for k in range(100, 109) if k in bot._translated],
        "requeued": (batches, edited.updated),
        "stats": bot.stats.get(111),
    }


PROBES = {
    "translatebot/bot/embeds.py:translation_embed[pin-bt]": _embeds,
    "translatebot/bot/batching.py:PendingMessage.absorb[pin-bt]": _absorb,
    "translatebot/api/client.py:TranslationAPIClient.chat[pin-bt]": _chat,
    "translatebot/api/client.py:TranslationAPIClient.translate_batch[pin-bt]": _translate_batch,
    "translatebot/api/client.py:TranslationAPIClient.translate_single[pin-bt]": _translate_single,
    "translatebot/api/client.py:TranslationAPIClient._record_failure[pin-bt]": _record_failure,
    "translatebot/api/client.py:TranslationAPIClient.acquire[pin-bt]": _acquire,
    "translatebot/bot/core.py:TranslateBot._take_packed[pin-bt]": _take_packed,
    "translatebot/bot/core.py:TranslateBot._auto_translate_applies[pin-bt]": _auto_applies,
    "translatebot/bot/core.py:TranslateBot._post_translations[pin-bt]/*": _post_translations,
}
