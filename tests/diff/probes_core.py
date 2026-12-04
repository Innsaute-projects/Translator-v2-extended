"""Differential probes for check-scope (kickoff set; bug-hunt tasks add their own probes_<area>.py files).

PROBES maps an area ("<file in the current layout>:<function>") to a function of `ns`, which returns a value
whose repr is compared between the baseline and the current checkout. ns("<name>") looks up an original
top-level name in either layout; ns.build_bot() builds the bot offline; ns.run(coro) runs a coroutine.
An area ending in "/*" returns a dict, expanded into one area per key.
Probes must be deterministic and offline: no network, no clock-dependent values in the result.
"""

DETECTION_CORPUS = [
    "hello there, how is everyone doing today?",
    "bonjour tout le monde, comment allez-vous aujourd'hui ?",
    "こんにちは、今日はみんな元気ですか？",
    "hola amigos, vamos a jugar esta noche",
    "gg wp ez",
    "lol",
    "check https://example.com/page <@123456> <:smile:987654> `code here`",
    "wkwk iya bang nanti malam kita main bareng ya",
    "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt.",
    "",
]

MODEL_REPLIES = [
    '{"translations": [{"id": 0, "translation": "Hello", "source_language": "fr", "note": ""}]}',
    '```json\n[{"id": 0, "translation": "Hi", "source_language": "es"}, {"id": 1, "translation": "SKIP"}]\n```',
    "SKIP",
    '{"translations": "SKIP"}',
    "not json at all",
    'Sure! {"id": 1, "translation": "Bye", "source_language": "de", "note": "slang"} trailing',
    '[{"id": "0", "translation": "", "source_language": "ja"}]',
]


def _items(ns, *texts):
    item = ns("TranslationItem")
    return [item(text, context=f"ctx {i}") for i, text in enumerate(texts)]


def _results(results):
    return [(r.translation, r.source_language, r.note, r.answer, r.skipped, r.failed) for r in results]


def _commands(ns):
    bot = ns.build_bot()
    return {c.name: c.to_dict(bot.tree) for c in bot.tree.get_commands()}


def _settings(ns):
    samples = ["", "en", "FR", "fr-CA", "zh-cn", "off", "0", "-1", "1.5", "abc", "true", "no", "5", "100",
               "dedicated_channel", "123456789012345678", "🌐", "<:x:123>", "hello world", "pirate"]
    out = {}
    for key, setting in ns("SETTINGS").items():
        row = []
        for raw in samples:
            try:
                row.append(setting.parse(raw))
            except ValueError as exc:
                row.append(f"ValueError: {exc}")
        out[key] = row
    return out


def _stores(ns):
    out = {}
    for name in ("GuildAuthStore", "AutoTranslateStore", "MuteStore", "GlossaryStore", "NotMeStore",
                 "StatsStore", "CommandSyncStore", "AskConfigStore", "ApiKeyStore"):
        out[name] = ns(name)().dump()
    glossary = ns("GlossaryStore")()
    out["GlossaryStore.ops"] = [glossary.add(111, "gg"), glossary.add(111, "Nami"), glossary.remove(222, "nakama"),
                                glossary.terms(111), glossary.terms(222)]
    notme = ns("NotMeStore")()
    out["NotMeStore.ops"] = [notme.toggle(111, 201), notme.toggle(111, 205), notme.set_locked(111, 205, True),
                             notme.user_ids(111), notme.locked_user_ids(111)]
    auto = ns("AutoTranslateStore")()
    out["AutoTranslateStore.is_enabled"] = [auto.is_enabled(g, c, p) for g, c, p in
                                            [(111, 3001, None), (111, 3002, None), (111, 9, 3002), (222, 9, None),
                                             (222, 4001, None), (333, 1, None)]]
    return out


PROBES = {
    "translatebot/commands:/*": _commands,
    "translatebot/config.py:SETTINGS/*": _settings,
    "translatebot/config.py:config_problems": lambda ns: ns("config_problems")(),
    "translatebot/text.py:detect_foreign_language": lambda ns: [ns("detect_foreign_language")(t) for t in DETECTION_CORPUS],
    "translatebot/text.py:_clean_for_detection": lambda ns: [ns("_clean_for_detection")(t) for t in DETECTION_CORPUS],
    "translatebot/text.py:_parse_duration": lambda ns: [ns("_parse_duration")(r) for r in
                                                       ["30m", "2h", "7d", "10s", "", "5", "1w", " 3H ", "0m"]],
    "translatebot/text.py:_parse_message_link": lambda ns: [ns("_parse_message_link")(r) for r in [
        "https://discord.com/channels/111/3001/555", "555", "https://discord.com/channels/@me/3001/555",
        "nonsense", " 777 ", "https://discord.com/channels/111/3001/555/"]],
    "translatebot/text.py:_truncate": lambda ns: [ns("_truncate")("abcdefghij", n) for n in (-1, 0, 2, 3, 4, 9, 10, 11)],
    "translatebot/text.py:_chunk_lines": lambda ns: ns("_chunk_lines")(["a" * 30, "b" * 30, "c" * 50, "d"], 64),
    "translatebot/text.py:_emoji_key": lambda ns: [ns("_emoji_key")(e) for e in ["🌐", "<:x:123>", "<a:y:456>", "❤️"]],
    "translatebot/text.py:_normalize_language_arg": lambda ns: [ns("_normalize_language_arg")(r) for r in
                                                               [None, "  Brazilian   Portuguese ", "x" * 40]],
    "translatebot/prompts.py:render_prompt": lambda ns: [
        ns("render_prompt")(ns("BATCH_PROMPT"), "en", None),
        ns("render_prompt")(ns("SINGLE_PROMPT"), "ja", ["Kirito", 'say "hi"'])],
    "translatebot/api/parsing.py:_parse_batch": lambda ns: [
        _results(ns("_parse_batch")(reply, _items(ns, "Bonjour", "Hola"), "en")) for reply in MODEL_REPLIES],
    "translatebot/api/parsing.py:_parse_batch[single]": lambda ns: [
        _results(ns("_parse_batch")(reply, _items(ns, "Bonjour"), "en")) for reply in MODEL_REPLIES],
    "translatebot/api/parsing.py:fit_to_budget": lambda ns: [
        ns("fit_to_budget")(_items(ns, "x" * 500, "y" * 100), budget) for budget in (10000, 400, 100)],
    "translatebot/api/parsing.py:batch_budget": lambda ns: [ns("batch_budget")("en", None), ns("batch_budget")("ja", ["a", "b"])],
    "translatebot/api/parsing.py:_retry_after": lambda ns: [ns("_retry_after")(h) for h in
                                                          [{}, {"Retry-After": "12"}, {"Retry-After": "-3"}, {"Retry-After": "soon"}]],
    "translatebot/api/keys.py:normalize_endpoint": lambda ns: [ns("normalize_endpoint")(u) for u in
                                                              ["https://x.ai/v1", "https://x.ai/v1/", "https://x.ai/v1/chat/completions/"]],
    "translatebot/stores/*": _stores,
    "translatebot/bot/embeds.py:translation_embed": lambda ns: ns("translation_embed")(
        ns("TranslationResult")("Hello", source_language="fr", note="a note"), "Bonjour", "en", footer="f").to_dict(),
}
