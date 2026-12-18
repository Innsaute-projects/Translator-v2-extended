"""Signature shims for probes that run on both the baseline and the current checkout (not a probe file itself).

Task 26 (multi-server M1) made lower layers take the server's settings as parameters instead of reading `cfg`.
Each helper here calls the function the way its signature in the loaded tree expects. For the settings it passes
what the old code read: `cfg` itself (it has every setting attribute, as a GuildSettings snapshot does) or its
TRANSLATION_NOTE_PERSONALITY. So a probe returns the same value on both sides.

Task 37 (prompt redesign) added `max_context` (the server's MAX_CONTEXT_MESSAGES) to the prompt and budget
functions, made TranslationItem carry a list of context messages instead of a context string, made translate_single
take an item, and removed fit_to_budget. The helpers below call either form; values differ where behaviour changed.
"""
import importlib
import inspect
import itertools

_context_ids = itertools.count(1)


def _takes(function, parameter):
    return parameter in inspect.signature(function).parameters


def detect_foreign_language(ns, text):
    function = ns("detect_foreign_language")
    return function(text, ns("cfg")) if _takes(function, "settings") else function(text)


def _settings_args(ns, function):
    """The trailing settings arguments `function` takes: personality, then max_context."""
    args = []
    if _takes(function, "personality"):
        args.append(ns("cfg").TRANSLATION_NOTE_PERSONALITY)
    if _takes(function, "max_context"):
        args.append(ns("cfg").MAX_CONTEXT_MESSAGES)
    return args


def render_prompt(ns, template, target_language, glossary_terms):
    function = ns("render_prompt")
    return function(template, target_language, glossary_terms, *_settings_args(ns, function))


def batch_budget(ns, target_language, glossary_terms):
    function = ns("batch_budget")
    return function(target_language, glossary_terms, *_settings_args(ns, function))


def personality(ns, method):
    """Keyword arguments for TranslationAPIClient.translate_batch / translate_single: `personality=` and
    `max_context=` when taken."""
    kwargs = {}
    if _takes(method, "personality"):
        kwargs["personality"] = ns("cfg").TRANSLATION_NOTE_PERSONALITY
    if _takes(method, "max_context"):
        kwargs["max_context"] = ns("cfg").MAX_CONTEXT_MESSAGES
    return kwargs


def translation_item(ns, text, context=""):
    """TranslationItem(text, context) on either form; the new form gets `context` as one earlier message."""
    item = ns("TranslationItem")
    if "author" not in getattr(item, "__dataclass_fields__", {}):
        return item(text, context)
    message = importlib.import_module(item.__module__).ContextMessage
    return item(text, context=(message(next(_context_ids), "", context),) if context else ())


def fit_to_budget(ns, items, budget):
    """fit_to_budget(items, budget), or a note on the tree that no longer has it."""
    try:
        function = ns("fit_to_budget")
    except (LookupError, KeyError):
        return "fit_to_budget removed (task 37, decisions.md P6: nothing is cut to fit)"
    return function(items, budget)


def translate_single(ns, client, text, target_language, glossary_terms, context="", query=""):
    """The coroutine of client.translate_single for `text` with `context`, on either form."""
    method = client.translate_single
    if _takes(method, "item"):
        return method(translation_item(ns, text, context), target_language, glossary_terms, query=query,
                      **personality(ns, method))
    return method(text, target_language, glossary_terms, context=context, query=query, **personality(ns, method))


def on_demand_note(ns):
    function = ns("_on_demand_note")
    return function(ns("cfg")) if _takes(function, "settings") else function()


def output_channel(ns, pending, dedicated):
    function = ns("TranslateBot")._output_channel
    return function(pending, dedicated, ns("cfg")) if _takes(function, "settings") else function(pending, dedicated)


def config_problems(ns):
    """Task 28 made config_problems check one given set of values; the old one read `cfg` itself."""
    function = ns("config_problems")
    return function(ns("cfg")) if _takes(function, "settings") else function()


def config_command(bot, action):
    """The slash command for a /config `action` ("show" or "set"): task 28 made /config a group; before, one
    "config" command showed a value without `value` and set it with one."""
    from discord import app_commands
    return f"config {action}" if isinstance(bot.tree.get_command("config"), app_commands.Group) else "config"
