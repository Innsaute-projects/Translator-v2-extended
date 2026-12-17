"""Signature shims for probes that run on both the baseline and the current checkout (not a probe file itself).

Task 26 (multi-server M1) made lower layers take the server's settings as parameters instead of reading `cfg`.
Each helper here calls the function the way its signature in the loaded tree expects. For the settings it passes
what the old code read: `cfg` itself (it has every setting attribute, as a GuildSettings snapshot does) or its
TRANSLATION_NOTE_PERSONALITY. So a probe returns the same value on both sides.
"""
import inspect


def _takes(function, parameter):
    return parameter in inspect.signature(function).parameters


def detect_foreign_language(ns, text):
    function = ns("detect_foreign_language")
    return function(text, ns("cfg")) if _takes(function, "settings") else function(text)


def render_prompt(ns, template, target_language, glossary_terms):
    function = ns("render_prompt")
    if _takes(function, "personality"):
        return function(template, target_language, glossary_terms, ns("cfg").TRANSLATION_NOTE_PERSONALITY)
    return function(template, target_language, glossary_terms)


def batch_budget(ns, target_language, glossary_terms):
    function = ns("batch_budget")
    if _takes(function, "personality"):
        return function(target_language, glossary_terms, ns("cfg").TRANSLATION_NOTE_PERSONALITY)
    return function(target_language, glossary_terms)


def personality(ns, method):
    """Keyword arguments for TranslationAPIClient.translate_batch / translate_single: `personality=` when taken."""
    return {"personality": ns("cfg").TRANSLATION_NOTE_PERSONALITY} if _takes(method, "personality") else {}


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
