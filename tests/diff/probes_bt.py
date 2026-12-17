"""Differential probes for the BT bug hunt (task 12): values the BT findings are about, so a fix shows up in check-scope.

Offline and clock-free: Discord objects are plain stand-ins.
"""
import datetime
from types import SimpleNamespace
from diff import sigcompat

CREATED = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)


def _message(id, guild_id=111, channel_id=3001):
    channel = SimpleNamespace(id=channel_id, guild=SimpleNamespace(id=guild_id))
    author = SimpleNamespace(id=206, bot=False, display_name="Frieda",
                             display_avatar=SimpleNamespace(url="https://cdn.example/a.png"))
    return SimpleNamespace(id=id, content="Hallo", channel=channel, guild=SimpleNamespace(id=guild_id), author=author,
                           created_at=CREATED, jump_url=f"https://discord.com/channels/{guild_id}/{channel_id}/{id}")


def _embed_total(ns):
    """BH-BT-5: total embed characters for the longest parts (Discord allows 6000)."""
    result = ns("TranslationResult")("t" * 5000, source_language="de", note="n" * 2000, answer="a" * 2000)
    data = ns("translation_embed")(result, "o" * 3000, "en", _message(1), badge="✏️ 🔦 ", footer="foot").to_dict()
    parts = [data.get("description", ""), data["author"]["name"], data["footer"]["text"]]
    parts += [f["name"] + f["value"] for f in data["fields"]]
    return sum(len(p) for p in parts)


def _output_channel(ns):
    """BH-BT-4: where each server posts in dedicated mode, with the dedicated channel in guild 111 or missing."""
    cfg, pending = ns("cfg"), ns("PendingMessage")
    saved = cfg.OUTPUT_MODE
    cfg.OUTPUT_MODE = "dedicated_channel"
    try:
        dedicated = SimpleNamespace(id=3950, guild=SimpleNamespace(id=111))
        out = {}
        for name, target in (("dedicated-in-111", dedicated), ("dedicated-missing", None)):
            for guild_id, channel_id in ((111, 3001), (222, 4001)):
                channel = sigcompat.output_channel(ns, pending(_message(1, guild_id, channel_id)), target)
                out[f"{name}|guild {guild_id}"] = getattr(channel, "id", None)
        return out
    finally:
        cfg.OUTPUT_MODE = saved


def _take_packed_order(ns):
    """BH-BT-17: which queued items one call takes when an earlier item does not fit."""
    bot = ns.build_bot()
    item = ns("TranslationItem")
    budget = sigcompat.batch_budget(ns, ns("cfg").TARGET_LANGUAGE, bot.glossary.terms(111))
    bot._queue = [(SimpleNamespace(message=_message(i)), item(text)) for i, text in
                  enumerate(["a" * 10, "b" * budget, "c" * 10])]
    taken = bot._take_packed()
    return [e[0].message.id for e in taken], [e[0].message.id for e in bot._queue]


PROBES = {
    "translatebot/bot/embeds.py:translation_embed[bt]": _embed_total,
    "translatebot/bot/core.py:TranslateBot._output_channel[bt]": _output_channel,
    "translatebot/bot/core.py:TranslateBot._take_packed[bt]": _take_packed_order,
}
