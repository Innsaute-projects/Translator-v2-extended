"""Differential probes for the multi-server plumbing (task 26): every setting that now reaches the pipeline through a
per-server snapshot, set to a non-default value in `cfg`, then driven through each path that reads it.

Areas carry the suffix "[multi]". The model is a stub of TranslationAPIClient.complete that records what it was sent
(the rendered system prompt and payload) and answers in the shape the request asks for, so nothing leaves the process.
Discord is the offline fake world (tests/fakes). Only values that are the same on every run are returned.
"""
import asyncio
import json

from fakes import FakeDiscord

GERMAN = "Guten Morgen, wie geht es euch allen heute Abend?"
SETTINGS = {
    "TARGET_LANGUAGE": "fr", "TRANSLATION_NOTE_PERSONALITY": "dry", "FORCE_TRANSLATE_EMOJI": "\U0001F525",
    "MAX_CONTEXT_MESSAGES": 1, "MIN_TEXT_LENGTH": 4, "LANGDETECT_CONFIDENCE_THRESHOLD": 0.5,
    "DETECTION_TARGET_CONFIDENCE": 0.1, "DETECTION_WORD_MARGIN": 0.5, "DETECTION_SENSITIVITY": 0.5,
    "BATCH_WINDOW_SECONDS": 60.0, "MAX_BATCH_AGE_SECONDS": 120.0, "LOG_CHANNEL_ID": 3001,
}


def _world(ns, **overrides):
    """The bot on the fake world with SETTINGS (plus `overrides`) in cfg and a recording model stub."""
    cfg = ns("cfg")
    for key, value in {**SETTINGS, **overrides}.items():
        setattr(cfg, key, value)
    bot = ns.build_bot()
    world = FakeDiscord().standard()
    world.attach(bot)
    for store in vars(bot).values():  # nothing is written to the side's data dir, which later probes read
        if callable(getattr(store, "save", None)) and callable(getattr(store, "dump", None)):
            store.save = lambda: True
    sent = []

    async def complete(messages, temperature, key=None):
        sent.append([m["content"] for m in messages])
        payload = json.loads(messages[-1]["content"])
        if "messages" in payload or "channels" in payload:  # the batch shape before / since task 37
            items = payload.get("messages") or [entry for channel in payload["channels"]
                                                for entry in channel["transcript"] if "id" in entry]
            return json.dumps({"translations": [
                {"id": item["id"], "translation": "T:" + item["text"][:20], "source_language": "de", "note": "n"}
                for item in items]})
        text = payload["text"] if "text" in payload else next(e for e in payload["transcript"] if "id" in e)["text"]
        return json.dumps({"translation": "T:" + text[:20], "source_language": "de", "note": "n",
                           "answer": "A" if payload["query"] else ""})
    bot.api.complete = complete
    return bot, world, sent


def _posts(channel):
    out = []
    for message in channel.sent:
        embed = message.embed.to_dict() if message.embed else None
        if embed:
            embed.pop("timestamp", None)
        out.append((message.content, embed))
    return out


def _replies(interaction):
    return [(s.kind, s.content, [e.to_dict() for e in s.embeds], s.ephemeral) for s in interaction.sent]


def _with_cfg(ns, run):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    try:
        return run()
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)


def _reaction(ns):
    """Reaction path: emoji check, target language, context size, personality, footer; then a second reaction."""
    def run():
        bot, world, sent = _world(ns)
        channel = world.channels[3002]

        async def go():
            world.message(channel, world.member_of(111, 205), "Hallo zusammen, schon wach?")
            message = world.message(channel, world.member_of(111, 206), GERMAN)
            await world.react(message, world.member_of(111, 205))  # the default emoji: not the configured one
            await world.react(message, world.member_of(111, 205), "\U0001F525")
            await world.react(message, world.member_of(111, 201), "\U0001F525")  # same revision: ignored
            return message
        message = asyncio.run(go())
        return {"model": sent, "posts": _posts(channel), "remembered": message.id in bot._reaction_translated}
    return _with_cfg(ns, run)


def _dedicated(ns):
    """Dedicated mode: a reachable channel of the server, and a missing one (alert to the log channel)."""
    def run():
        out = {}
        for name, target in (("reachable", 3000), ("missing", 123)):
            bot, world, sent = _world(ns, OUTPUT_MODE="dedicated_channel", TRANSLATIONS_CHANNEL_ID=target)
            source = world.channels[3002]

            async def go():
                message = world.message(source, world.member_of(111, 206), GERMAN)
                await world.react(message, world.member_of(111, 205), "\U0001F525")
            asyncio.run(go())
            out[name] = {"source": _posts(source), "dedicated": _posts(world.channels[3000]),
                         "log": [d for _, e in _posts(world.channels[3001]) if e for d in [e.get("description")]]}
        return out
    return _with_cfg(ns, run)


def _auto(ns):
    """Auto path, step by step: detection, the batch window, flush (cache, context), packing, the batch call, posting."""
    def run():
        bot, world, sent = _world(ns)
        channel = world.channels[3000]

        async def go():
            world.message(channel, world.member_of(111, 205), "Wer kommt heute Abend mit?")
            first = await world.say(channel, world.member_of(111, 206), GERMAN)
            await world.say(channel, world.member_of(111, 206), "Bonjour tout le monde, comment allez-vous ?")  # target
            batch = bot._batches.get(channel.id)
            window = batch is not None and batch.task is not None and not batch.task.done()
            await bot._flush(channel.id)
            if batch is not None and batch.task is not None:
                batch.task.cancel()
            packed = bot._take_packed() if bot._queue else []
            key = bot.keys.keys[0]
            await bot._translate_queued(key, packed)
            return first, window, len(packed)
        first, window, packed = asyncio.run(go())
        return {"window_open": window, "packed": packed, "model": sent, "posts": _posts(channel),
                "translated": first.id in bot._translated}
    return _with_cfg(ns, run)


def _commands(ns):
    """/translate text and message, the Translate menu (cache hit after a reaction), /translate range (and its
    budget refusal), and the /autotranslate mute note."""
    def run():
        bot, world, sent = _world(ns)
        channel = world.channels[3002]
        mod = world.member_of(111, 205)
        out = {}

        async def go():
            message = world.message(channel, world.member_of(111, 206), GERMAN)
            other = world.message(channel, world.member_of(111, 206), "Bis morgen, schlaft gut!")
            steps = [
                ("translate text", {"text": "Wie geht's?", "query": "warum?"}),
                ("translate text", {"text": "Wie geht's?"}),
                ("translate message", {"message": str(other.id)}),
                ("translate range", {"from_message": str(message.id), "to_message": str(other.id)}),
                ("autotranslate mute", {"user": world.member_of(111, 206)}),
            ]
            for name, options in steps:
                interaction = world.interaction(mod, channel)
                await world.command(name, interaction, reraise=False, **options)
                out[name + " " + ",".join(sorted(options))] = (_replies(interaction), repr(interaction.error))
            await world.react(message, mod, "\U0001F525")
            interaction = world.interaction(mod, channel)
            await world.context_menu("Translate", interaction, message, reraise=False)
            out["menu"] = (_replies(interaction), repr(interaction.error))
        asyncio.run(go())
        out["model"] = sent
        return out
    return _with_cfg(ns, run)


def _range_budget(ns):
    """/translate range over budget: the personality is part of the prompt the budget is counted from."""
    def run():
        bot, world, sent = _world(ns, MAX_CONTEXT_TOKENS=700)
        channel = world.channels[3002]
        mod = world.member_of(111, 205)

        async def go():
            first = world.message(channel, world.member_of(111, 206), "x" * 300)
            last = world.message(channel, world.member_of(111, 206), "y" * 300)
            interaction = world.interaction(mod, channel)
            await world.command("translate range", interaction, reraise=False,
                                from_message=str(first.id), to_message=str(last.id))
            return _replies(interaction)
        return {"replies": asyncio.run(go()), "model": sent}
    return _with_cfg(ns, run)


PROBES = {
    "translatebot/bot/core.py:TranslateBot.on_raw_reaction_add[multi]": _reaction,
    "translatebot/bot/core.py:TranslateBot._post_translations[multi]/*": _dedicated,
    "translatebot/bot/core.py:TranslateBot.on_message[multi]": _auto,
    "translatebot/commands/translate.py:register[multi]/*": _commands,
    "translatebot/commands/translate.py:_range_fits_budget[multi]": _range_budget,
}
