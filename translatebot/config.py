"""Configuration: environment, logging, constants and the editable settings table.

Importing this module has side effects, in this order: it reads `.env` (`load_dotenv`), configures logging and
reads the module-level constants below from the environment. The editable settings in `SETTINGS` are not read
at import time; `load_config()` fills `cfg` from them at startup, and a bot-wide `/config set` or `reset` changes
single values on `cfg` (a server's own values are in stores/guild_config.py).

Paths: BASE_DIR is the repository root. ENV_FILE and DATA_DIR can be redirected with the
TRANSLATOR_ENV_FILE and TRANSLATOR_DATA_DIR environment variables (tests do this).
"""
import logging
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Set

from dotenv import load_dotenv
from lingua import Language

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = Path(os.getenv("TRANSLATOR_ENV_FILE") or BASE_DIR / ".env")
DATA_DIR = Path(os.getenv("TRANSLATOR_DATA_DIR") or BASE_DIR / "data")


def _load_env_file() -> None:
    """Read `.env` into the environment. Values are taken literally: `${NAME}` is not expanded from other
    variables (/config writes whatever an admin typed, so expanding it could copy a secret into a setting)."""
    load_dotenv(ENV_FILE, interpolate=False)


_load_env_file()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("translate_bot")


# Malformed numbers and ID lists in the environment, by variable name. They are recorded while this module is
# imported (a raise here would be a bare traceback), each constant keeps a usable default, and load_config()
# reports them so startup stops with a readable list.
_ENV_PROBLEMS: Dict[str, str] = {}


def _env_number(env_name: str, kind: type, default: Any) -> Any:
    """An int or float from an environment variable; `default` when it is unset, blank or malformed (the
    malformed case is recorded in _ENV_PROBLEMS)."""
    raw = (os.getenv(env_name) or "").strip()
    if not raw:
        return default
    try:
        value = kind(raw)
        if kind is float and not math.isfinite(value):
            raise ValueError
    except ValueError:
        _ENV_PROBLEMS[env_name] = f"{env_name} must be {'a whole number' if kind is int else 'a finite number'}, got {raw[:40]!r}"
        return default
    return value


def _env_count(env_name: str, default: int) -> int:
    """A whole number of at least 1 from an environment variable; `default` when it is unset, blank, malformed or
    below 1 (the last two are recorded in _ENV_PROBLEMS, so startup stops with a line naming the variable)."""
    value = _env_number(env_name, int, default)
    if value < 1:
        _ENV_PROBLEMS[env_name] = f"{env_name} must be at least 1, got {value}"
        return default
    return value


def _id_set(env_name: str) -> Set[int]:
    """The comma-separated integers in an environment variable (empty or unset: no IDs). An entry that is not a
    whole number is skipped and recorded in _ENV_PROBLEMS."""
    ids = set()
    bad = []
    for part in (os.getenv(env_name) or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            bad.append(part[:40])
    if bad:
        _ENV_PROBLEMS[env_name] = f"{env_name} has entries that are not whole numbers: {', '.join(repr(part) for part in bad)}"
    return ids


# Fixed at startup from the environment. Changing them means editing .env and restarting.
TOKEN = os.getenv("DISCORD_BOT_TOKEN") or ""
MASTER_PASSWORD = os.getenv("MASTER_PASSWORD") or ""
OWNER_USER_ID = _env_number("OWNER_USER_ID", int, 0)
WATCHED_CHANNEL_IDS = _id_set("WATCHED_CHANNEL_IDS")
IGNORED_USER_IDS = _id_set("IGNORED_USER_IDS")
CACHE_MAX_ENTRIES = _env_number("CACHE_MAX_ENTRIES", int, 20000)
CACHE_MAX_CHARS = _env_number("CACHE_MAX_CHARS", int, 8000000)
RANGE_TRANSLATE_COOLDOWN = _env_number("RANGE_TRANSLATE_COOLDOWN_SECONDS", float, 60.0)
PASSWORD_ATTEMPT_COOLDOWN = _env_number("PASSWORD_ATTEMPT_COOLDOWN_SECONDS", float, 10.0)
RANGE_QUEUE_MAX = _env_number("RANGE_QUEUE_MAX", int, 3)
RANGE_QUEUE_PER_GUILD = 2  # one server may hold at most this many of the RANGE_QUEUE_MAX slots
ON_DEMAND_COOLDOWN = 5.0  # seconds, per user: reactions, the Translate menu, /translate text|message, edits
GLOSSARY_MAX_TERMS = 100  # per server
GLOSSARY_MAX_TERM_CHARS = 50  # characters per term
ASK_DAILY_LIMIT_MAX = 1000  # the largest per-user daily limit /askallow accepts
MIGRATION_RETRY_DELAYS = (5.0, 10.0, 15.0)  # seconds; the one-time .env migration retries unresolved channels
# Post locks (/postlock)
HELD_MESSAGE_SECONDS = 300.0  # how long the text of a message deleted in a locked post can be asked back
HELD_MESSAGES_PER_USER = 5  # the newest ones, per person and post
POST_LOCK_PICKS = 25  # people and roles per post, and forums per server (Discord's limit for one menu)
PANEL_TIMEOUT_SECONDS = 600.0  # a /postlock panel stops working after this long unused (Discord allows 15 min)

# Fixed limits (not configurable)
CHARS_PER_TOKEN = 4
MAX_TRACKED_MESSAGES = _env_count("MAX_TRACKED_MESSAGES", 5000)  # per kind of remembered message, all servers together
MAX_INPUT_CHARS = 4000
MAX_LANGUAGE_CHARS = 30
RANGE_MAX_MESSAGES = 50
ASK_HISTORY_MAX_TURNS = 12
ASK_MAX_CHANNEL_HISTORY = 50
STATS_SAVE_INTERVAL = 60
# Characters each item adds to a request beyond its text and context (JSON keys, id, punctuation).
ITEM_OVERHEAD_CHARS = 40
# API keys: minimum seconds between calls on one key (default for /apikey add), and the cooldowns (seconds) after a failure.
DEFAULT_KEY_INTERVAL = 5.0
ERROR_COOLDOWN = 30.0
RATE_LIMIT_COOLDOWN = 60.0
MAX_RATE_LIMIT_COOLDOWN = 600.0
MAX_COOLDOWN_WAIT = 30.0
# Translation API client: request timeout, sampling temperatures, and the smallest /ask history budget (characters).
API_TIMEOUT_SECONDS = 90
TRANSLATION_TEMPERATURE = 0.2
ASK_TEMPERATURE = 0.7
MIN_ASK_HISTORY_CHARS = 500
# Model for the key imported from .env on the first run when TRANSLATION_MODEL is not set.
DEFAULT_MODEL = "glm-5.2:free"
# A channel translations can't be posted to alerts the log channel at most once per this many seconds.
POST_FAILURE_ALERT_INTERVAL = 600.0
# The public "couldn't translate" answer to a reaction is deleted after this many seconds; a message has one at a time.
REACTION_FAILURE_SECONDS = 60.0
# /autotranslate mute: the longest timed mute in seconds (365 days); leaving the duration empty mutes indefinitely.
MAX_MUTE_SECONDS = 365 * 24 * 3600

# ---------------------------------------------------------------------------
# Editable settings: one table drives startup loading, validation and /config
# ---------------------------------------------------------------------------

_OFF_WORDS = {"", "none", "off", "disabled", "disable", "false"}
_PERSONALITY_RESET_WORDS = {"", "none", "off", "neutral", "default"}
_CUSTOM_EMOJI_RE = re.compile(r"^<a?:\w+:(\d+)>$")  # <:name:id> or animated <a:name:id>; group 1 is the id

# The codes TARGET_LANGUAGE accepts ("en", "fr", "zh-cn", ...): every language the detector (lingua) knows, by its
# ISO 639-1 code, with Chinese also as "zh-cn" and "zh-tw"; plus the ones the bot accepted before lingua and keeps:
# "no" (lingua's Bokmal and Nynorsk together) and "kn", "ml", "ne", which lingua can't detect (see lingua_languages).
TARGET_LANGUAGE_CODES = {language.iso_code_639_1.name.lower() for language in Language.all()} | {
    "zh-cn", "zh-tw", "no", "kn", "ml", "ne"}


def _base_language(code: str) -> str:
    """'zh-CN' -> 'zh'."""
    return code.strip().lower().split("-")[0]


# Every ISO 639-1 code with its English name(s) and ISO 639-2 code(s), plus "zh-cn" and "zh-tw". A model answers with
# any of these, and each stands for its code (Norwegian Bokmal and Nynorsk for "no").
_LANGUAGE_ALIASES = {
    "aa": "afar aar", "ab": "abkhazian abk", "ae": "avestan ave", "af": "afrikaans afr", "ak": "akan aka",
    "am": "amharic amh", "an": "aragonese arg", "ar": "arabic ara", "as": "assamese asm", "av": "avaric ava",
    "ay": "aymara aym", "az": "azerbaijani aze", "ba": "bashkir bak", "be": "belarusian bel", "bg": "bulgarian bul",
    "bi": "bislama bis", "bm": "bambara bam", "bn": "bengali bangla ben", "bo": "tibetan bod tib", "br": "breton bre",
    "bs": "bosnian bos", "ca": "catalan valencian cat", "ce": "chechen che", "ch": "chamorro cha", "co": "corsican cos",
    "cr": "cree cre", "cs": "czech ces cze", "cu": "church-slavic old-church-slavonic chu", "cv": "chuvash chv",
    "cy": "welsh cym wel", "da": "danish dan", "de": "german deu ger", "dv": "divehi dhivehi maldivian div",
    "dz": "dzongkha dzo", "ee": "ewe", "el": "greek ell gre", "en": "english eng", "eo": "esperanto epo",
    "es": "spanish castilian spa", "et": "estonian est", "eu": "basque eus baq", "fa": "persian farsi fas per",
    "ff": "fulah ful", "fi": "finnish fin", "fj": "fijian fij", "fo": "faroese fao", "fr": "french fra fre",
    "fy": "western-frisian frisian fry", "ga": "irish gle", "gd": "scottish-gaelic gaelic gla", "gl": "galician glg",
    "gn": "guarani grn", "gu": "gujarati guj", "gv": "manx glv", "ha": "hausa hau", "he": "hebrew heb",
    "hi": "hindi hin", "ho": "hiri-motu hmo", "hr": "croatian hrv", "ht": "haitian haitian-creole hat",
    "hu": "hungarian hun", "hy": "armenian hye arm", "hz": "herero her", "ia": "interlingua ina", "id": "indonesian ind",
    "ie": "interlingue occidental ile", "ig": "igbo ibo", "ii": "sichuan-yi nuosu iii", "ik": "inupiaq ipk", "io": "ido",
    "is": "icelandic isl ice", "it": "italian ita", "iu": "inuktitut iku", "ja": "japanese jpn", "jv": "javanese jav",
    "ka": "georgian kat geo", "kg": "kongo kon", "ki": "kikuyu kik", "kj": "kuanyama kua", "kk": "kazakh kaz",
    "kl": "kalaallisut greenlandic kal", "km": "khmer khm", "kn": "kannada kan", "ko": "korean kor", "kr": "kanuri kau",
    "ks": "kashmiri kas", "ku": "kurdish kur", "kv": "komi kom", "kw": "cornish cor", "ky": "kyrgyz kirghiz kir",
    "la": "latin lat", "lb": "luxembourgish letzeburgesch ltz", "lg": "ganda lug", "li": "limburgish lim",
    "ln": "lingala lin", "lo": "lao", "lt": "lithuanian lit", "lu": "luba-katanga lub", "lv": "latvian lav",
    "mg": "malagasy mlg", "mh": "marshallese mah", "mi": "maori mri mao", "mk": "macedonian mkd mac",
    "ml": "malayalam mal", "mn": "mongolian mon", "mr": "marathi mar", "ms": "malay msa may", "mt": "maltese mlt",
    "my": "burmese mya bur", "na": "nauru nau", "nb": "norwegian-bokmal bokmal nob", "nd": "north-ndebele nde",
    "ne": "nepali nep", "ng": "ndonga ndo", "nl": "dutch flemish nld dut", "nn": "norwegian-nynorsk nynorsk nno",
    "no": "norwegian nor", "nr": "south-ndebele nbl", "nv": "navajo nav", "ny": "chichewa nyanja nya", "oc": "occitan oci",
    "oj": "ojibwa oji", "om": "oromo orm", "or": "oriya odia ori", "os": "ossetian ossetic oss",
    "pa": "punjabi panjabi pan", "pi": "pali pli", "pl": "polish pol", "ps": "pashto pushto pus", "pt": "portuguese por",
    "qu": "quechua que", "rm": "romansh roh", "rn": "rundi kirundi run", "ro": "romanian moldovan ron rum",
    "ru": "russian rus", "rw": "kinyarwanda kin", "sa": "sanskrit san", "sc": "sardinian srd", "sd": "sindhi snd",
    "se": "northern-sami sme", "sg": "sango sag", "si": "sinhala sinhalese sin", "sk": "slovak slk slo",
    "sl": "slovenian slovene slv", "sm": "samoan smo", "sn": "shona sna", "so": "somali som", "sq": "albanian sqi alb",
    "sr": "serbian srp", "ss": "swati ssw", "st": "southern-sotho sot", "su": "sundanese sun", "sv": "swedish swe",
    "sw": "swahili swa", "ta": "tamil tam", "te": "telugu tel", "tg": "tajik tgk", "th": "thai tha",
    "ti": "tigrinya tir", "tk": "turkmen tuk", "tl": "tagalog filipino fil tgl", "tn": "tswana tsn",
    "to": "tonga tonga-islands ton", "tr": "turkish tur", "ts": "tsonga tso", "tt": "tatar tat", "tw": "twi",
    "ty": "tahitian tah", "ug": "uyghur uighur uig", "uk": "ukrainian ukr", "ur": "urdu urd", "uz": "uzbek uzb",
    "ve": "venda ven", "vi": "vietnamese vie", "vo": "volapuk vol", "wa": "walloon wln", "wo": "wolof wol",
    "xh": "xhosa xho", "yi": "yiddish yid", "yo": "yoruba yor", "za": "zhuang zha", "zu": "zulu zul",
    "zh-cn": "chinese mandarin simplified-chinese chinese-simplified zho chi cmn zh-hans",
    "zh-tw": "traditional-chinese chinese-traditional cantonese yue zh-hant",
}
# Norwegian Bokmal and Nynorsk are counted as "no", one Norwegian (TARGET_LANGUAGE "no" covers both).
_LANGUAGE_MERGED = {"nb": "no", "nn": "no"}
_LANGUAGE_BY_ALIAS = {
    alias: _LANGUAGE_MERGED.get(code, code) for code, aliases in _LANGUAGE_ALIASES.items() for alias in aliases.split()}
_LANGUAGE_BY_ALIAS.update(_LANGUAGE_MERGED)
_LANGUAGE_CODES = {_LANGUAGE_MERGED.get(code, code) for code in _LANGUAGE_ALIASES}


def normalize_language(label: str) -> str:
    """A language label from the model as one language code, or "unknown".

    Case and `_` versus `-` do not matter; an ISO 639-1 code, an English language name ("French") or an ISO 639-2
    code ("fra") is that language's two-letter code; a regional code ("en-US", "pt_BR") is its base language; "zh" is
    "zh-cn" and a Hant or TW/HK/MO region is "zh-tw". Anything else is "unknown"."""
    value = label.strip().lower().replace("_", "-").replace(" ", "-")
    if value in _LANGUAGE_CODES:
        return value
    if value in _LANGUAGE_BY_ALIAS:
        return _LANGUAGE_BY_ALIAS[value]
    base, _, region = value.partition("-")
    if base in ("zh", "zho", "chi", "chinese"):
        return "zh-tw" if region.split("-")[0] in ("tw", "hk", "mo", "hant") else "zh-cn"
    return base if base in _LANGUAGE_CODES else _LANGUAGE_BY_ALIAS.get(base, "unknown")


# Names that are not the first alias of their code in _LANGUAGE_ALIASES; "zh" is a base code TARGET_LANGUAGE accepts.
_LANGUAGE_NAME_OVERRIDES = {"zh-cn": "Simplified Chinese", "zh": "Chinese"}


def language_name(label: str) -> str:
    """A target language as the prompts write it: "Name (code)" ("English (en)", "Simplified Chinese (zh-cn)",
    "Chinese (zh)") when `label` is exactly a code of _LANGUAGE_ALIASES or one TARGET_LANGUAGE accepts (case and `_`
    versus `-` do not matter; the code is shown as given); any other label ("pt-BR", "Brazilian Portuguese",
    "cantonese", "klingon") as typed, so a typed /translate language keeps its detail."""
    code = label.strip().lower().replace("_", "-")
    accepted = code in TARGET_LANGUAGE_CODES or code in {_base_language(c) for c in TARGET_LANGUAGE_CODES}
    name = _LANGUAGE_NAME_OVERRIDES.get(code)
    if name is None and code in _LANGUAGE_ALIASES:
        name = _LANGUAGE_ALIASES[code].split()[0].replace("-", " ").title()
    if name is None or not (accepted or code in _LANGUAGE_ALIASES):
        return label
    return f"{name} ({code})"


def same_language(a: str, b: str) -> bool:
    """True when both labels are the same language once normalised ("zh", "zh-cn" and "zh-tw" count as the same;
    "English", "en_US" and "en" too). A label that is not recognised is compared by its own base code instead."""
    code_a, code_b = normalize_language(a), normalize_language(b)
    if "unknown" in (code_a, code_b):
        return _base_language(a) == _base_language(b)
    return _base_language(code_a) == _base_language(code_b)


# lingua's languages by ISO 639-1 code ("zh" is Chinese, "nb" Bokmal, "nn" Nynorsk).
_LINGUA_BY_CODE = {language.iso_code_639_1.name.lower(): language for language in Language.all()}


def lingua_languages(code: str) -> frozenset:
    """The lingua languages that count as the language `code` (a TARGET_LANGUAGE value), matched by its normalised
    base code: "zh-tw" is Chinese, "no" (like "nb" and "nn") is Bokmal and Nynorsk together. Empty for a language
    lingua can't detect ("kn", "ml", "ne") or an unknown code."""
    normalized = normalize_language(code)
    if normalized == "unknown":
        normalized = code.strip().lower()
    base = _base_language(normalized)
    if base == "no":
        return frozenset({Language.BOKMAL, Language.NYNORSK})
    language = _LINGUA_BY_CODE.get(base)
    return frozenset({language}) if language is not None else frozenset()


def _language_code(raw: str) -> str:
    """One of TARGET_LANGUAGE_CODES ('zh-cn') or a bare base language ('zh'), lowercased."""
    value = raw.strip().lower()
    if value not in TARGET_LANGUAGE_CODES and value not in {_base_language(code) for code in TARGET_LANGUAGE_CODES}:
        raise ValueError("must be a language code like 'en', 'fr', 'ja' or 'zh-cn'")
    return value


def _number(kind: type, minimum: Optional[float] = None, maximum: Optional[float] = None,
            positive: bool = False) -> Callable[[str], Any]:
    """Parser for an int or float (`kind`), checked against `positive` and the `minimum`/`maximum` bounds."""
    def parse(raw: str) -> Any:
        try:
            value = kind(raw.strip())
        except ValueError:
            raise ValueError("must be a whole number" if kind is int else "must be a number") from None
        if kind is float and not math.isfinite(value):
            raise ValueError("must be a finite number")
        if positive and value <= 0:
            raise ValueError("must be greater than 0")
        if minimum is not None and maximum is not None and not minimum <= value <= maximum:
            raise ValueError(f"must be between {minimum} and {maximum}")
        if minimum is not None and maximum is None and value < minimum:
            raise ValueError(f"must be {minimum} or greater")
        return value
    return parse


def _choice(*options: str) -> Callable[[str], str]:
    """Parser that accepts one of `options` (case-insensitive) and returns it lowercased."""
    def parse(raw: str) -> str:
        value = raw.strip().lower()
        if value not in options:
            raise ValueError("must be " + " or ".join(f"'{option}'" for option in options))
        return value
    return parse


def _flag(raw: str) -> bool:
    """True for 1/true/yes/on, False for 0/false/no/off (any case); anything else is refused."""
    value = raw.strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise ValueError("must be 'true' or 'false'")


def _optional_id(raw: str) -> Optional[int]:
    """A Discord ID, or None when blank, '0' or an off-word ('none', 'off', ...)."""
    value = raw.strip()
    if value.lower() in _OFF_WORDS or value == "0":
        return None
    if not (value.isascii() and value.isdigit()):  # "²".isdigit() is True, but int() refuses it
        raise ValueError("must be a numeric ID")
    return int(value)


def _personality(raw: str) -> str:
    """The tone for translation notes with whitespace collapsed; '' (no personality) for a reset word."""
    value = " ".join(raw.split())
    if value.lower() in _PERSONALITY_RESET_WORDS:
        return ""
    if len(value) > 250:
        raise ValueError("must be 250 characters or fewer")
    return value


def _force_emoji(raw: str) -> str:
    """The emoji that triggers a forced translation; '' turns the feature off."""
    value = raw.strip()
    if value.lower() in _OFF_WORDS:
        return ""
    if _CUSTOM_EMOJI_RE.match(value) or _is_one_emoji(value):
        return value
    raise ValueError("must be a single emoji (unicode or custom like <:name:id>), or 'off' to disable")


# What may follow an emoji's first character inside the same emoji: variation selectors, the keycap mark, skin tones
# and tag characters (subdivision flags). A zero-width joiner joins the next emoji character onto it.
_EMOJI_CONTINUATION = {0xFE0E, 0xFE0F, 0x20E3} | set(range(0x1F3FB, 0x1F400)) | set(range(0xE0020, 0xE0080))
_ZWJ = 0x200D


def _is_regional_indicator(ch: str) -> bool:
    return 0x1F1E6 <= ord(ch) <= 0x1F1FF


def _is_one_emoji(value: str) -> bool:
    """True when `value` is exactly one emoji: one emoji character (a symbol, a keycap base followed by U+20E3, or a sign
    followed by the emoji selector U+FE0F) with its modifiers, a flag (two regional indicators), or a zero-width-joiner sequence of these."""
    chars = list(value)
    if not chars:
        return False
    i = 0
    while True:
        ch = chars[i]
        if _is_regional_indicator(ch):  # a flag is exactly two of them
            if i + 1 >= len(chars) or not _is_regional_indicator(chars[i + 1]):
                return False
            i += 2
        elif (unicodedata.category(ch) == "So" or (ch in "#*0123456789" and "\u20e3" in chars[i + 1:i + 3])
              or (not (ch.isascii() and ch.isalnum()) and not ch.isspace() and chars[i + 1:i + 2] == ["\ufe0f"])):
            # a symbol, a keycap, or any other sign shown as an emoji by U+FE0F (‼️, ℹ️, ↔️, 〰️)
            i += 1
        else:
            return False
        while i < len(chars) and ord(chars[i]) in _EMOJI_CONTINUATION:
            i += 1
        if i == len(chars):
            return True
        if ord(chars[i]) != _ZWJ or i + 1 == len(chars):
            return False
        i += 1


# Setting scopes (who may set a value; the fallback of each is decided in stores/guild_config.py):
#   "server": each server's own value, set by that server's owner, its administrators or the bot owner;
#   "guild":  a bot-wide default (bot owner) that a server may override (as for "server");
#   "global": one value for the whole bot, read from `cfg` only and set by the bot owner only.


@dataclass(frozen=True)
class Setting:
    """One editable setting. `key` is both the .env variable and the attribute on `cfg`; `parse` turns the raw
    text into the value (raising ValueError with a user-facing reason). `blank_means_default` is False only
    where a blank value is meaningful (FORCE_TRANSLATE_EMOJI: blank turns it off). `scope` is "server", "guild" or
    "global" (above) and decides who may change the value (see /config). `description` is the one line /config shows
    next to the key."""
    key: str
    default: str
    parse: Callable[[str], Any]
    invalidates_cache: bool = False
    blank_means_default: bool = True
    scope: str = "guild"
    description: str = ""

    def parse_raw(self, raw: Optional[str]) -> Any:
        """The value for raw text as .env or guild_config.json holds it: None, or a blank where blank means the
        default, gives the parsed default. Raises ValueError (with the user-facing reason) for a bad value."""
        if raw is None or (self.blank_means_default and not raw.strip()):
            raw = self.default
        return self.parse(raw)


# The settings that hold a channel id: a server's own value must be a channel of that server.
CHANNEL_SETTINGS = ("TRANSLATIONS_CHANNEL_ID", "LOG_CHANNEL_ID")

# Order matters: it is the order /config lists them and load_config reports errors in.
SETTINGS: Dict[str, Setting] = {setting.key: setting for setting in [
    Setting("TARGET_LANGUAGE", "en", _language_code, invalidates_cache=True,
            description="Language messages are translated into (a code like en, ja, zh-cn)."),
    Setting("BATCH_WINDOW_SECONDS", "5", _number(float, positive=True),
            description="Collects a channel's messages into one call until it's quiet this long."),
    Setting("MAX_BATCH_AGE_SECONDS", "30", _number(float, positive=True),
            description="Sends a busy channel's batch anyway once it's this many seconds old."),
    Setting("API_CALL_INTERVAL_SECONDS", "5.0", _number(float, 0), scope="global",
            description="Minimum seconds between two model calls, across all API keys."),
    Setting("ASK_DAILY_LIMIT", "20", _number(int, 0), scope="global",
            description="How many /ask questions each person gets per day (resets 00:00 UTC)."),
    Setting("OUTPUT_MODE", "same_channel", _choice("same_channel", "dedicated_channel"), scope="server",
            description="Post translations under each message, or all in one channel."),
    Setting("TRANSLATIONS_CHANNEL_ID", "", _optional_id, scope="server",
            description="Where translations go when OUTPUT_MODE is dedicated_channel."),
    Setting("MAX_CONTEXT_TOKENS", "5000", _number(int, positive=True), scope="global",
            description="Size limit for one model call (about 4 characters per token)."),
    # Detection: added to the score that says how likely a message is foreign (log-odds, see text._foreign_score): +1 makes
    # that about 3 times as likely, -1 a third.
    Setting("DETECTION_SENSITIVITY", "0", _number(float, -3.0, 3.0),
            description="Sensitivity, -3 to 3 (0 = normal): higher translates more, lower fewer."),
    Setting("MIN_TEXT_LENGTH", "8", _number(int, 1),
            description="Shorter messages need clearly foreign words (Chinese/Japanese/Korean exempt)."),
    Setting("MAX_CONTEXT_MESSAGES", "5", _number(int, 0),
            description="Earlier messages sent along with each one to explain it (0 = none)."),
    Setting("TRANSLATION_NOTE_PERSONALITY", "", _personality, invalidates_cache=True,
            description='Tone of the explanation notes, e.g. "friendly". Empty = neutral.'),
    Setting("ENABLE_REASONING", "true", _flag, scope="global",
            description="Let the model think before answering (slower, often better)."),
    Setting("REASONING_EFFORT", "low", _choice("low", "medium", "high"), scope="global",
            description="How long the model thinks when reasoning is on: low, medium, high."),
    Setting("LOG_CHANNEL_ID", "", _optional_id,
            description="Channel for the bot's alerts (failed posts, API key problems)."),
    Setting("FORCE_TRANSLATE_EMOJI", "\U0001F310", _force_emoji, blank_means_default=False,
            description="Reacting with this emoji translates a message. Empty = off."),
]}

# The loaded values of SETTINGS, one attribute per key. Empty until load_config() runs; always read it
# through this one object (never copy a value out of it into a module constant).
cfg = SimpleNamespace()


class GuildSettings:
    """A read-only snapshot of one server's effective settings (or the global ones, for no server).

    Attributes have the names of SETTINGS (`settings.TARGET_LANGUAGE`). It only holds values already resolved;
    which source each key falls back to is decided by `GuildConfigStore.settings_for` (stores/guild_config.py).
    Take one snapshot per operation (event, command, batch flush) and pass it down, so a /config change in the
    middle of an operation never splits it. Build one with `TranslateBot.settings_for(guild_id)`, which also records
    `revision`: the config revision the values were read under (cached translations are looked up and stored under
    it), or None for a snapshot made without a bot.
    """
    __slots__ = ("_values", "_sources", "revision")

    def __init__(self, values: Dict[str, Any], sources: Dict[str, str], revision: Optional[Any] = None):
        """`values`: every key of SETTINGS; `sources`: per key, "server", "global" or "default" (see source())."""
        object.__setattr__(self, "_values", dict(values))
        object.__setattr__(self, "_sources", dict(sources))
        object.__setattr__(self, "revision", revision)

    def __getattr__(self, name: str) -> Any:
        try:
            return self._values[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("GuildSettings is read-only")

    def with_value(self, key: str, value: Any) -> "GuildSettings":
        """A copy with one value replaced (its source becomes "server"), to check a change before it is made."""
        return GuildSettings({**self._values, key: value}, {**self._sources, key: "server"}, self.revision)

    def same_values(self, other: "GuildSettings") -> bool:
        """True when both snapshots hold the same value for every setting (their revisions may differ)."""
        return self._values == other._values

    def source(self, key: str) -> str:
        """Where the value comes from: "server" (this server's override), "global" (a global value that differs
        from the built-in default) or "default"."""
        return self._sources[key]

    def __repr__(self) -> str:
        return f"GuildSettings({self._values!r}, revision={self.revision!r})"


def config_problems(settings: Any) -> List[str]:
    """Problems that involve several settings at once (each setting is already valid on its own).

    `settings` is one set of effective values with the SETTINGS as attributes: `cfg` (the global values, checked at
    startup and on a bot-wide /config change) or a server's GuildSettings snapshot (checked on a server change)."""
    problems = []
    if settings.MAX_BATCH_AGE_SECONDS < settings.BATCH_WINDOW_SECONDS:
        problems.append("MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS")
    if settings.OUTPUT_MODE == "dedicated_channel" and not settings.TRANSLATIONS_CHANNEL_ID:
        problems.append("TRANSLATIONS_CHANNEL_ID is required when OUTPUT_MODE=dedicated_channel")
    return problems


def load_config() -> List[str]:
    """Fill `cfg` from the environment. Returns the problems found (empty means the config is usable).

    A setting that fails to parse keeps its previous value. Cross-setting problems are only reported once
    every individual setting and the required secrets are valid."""
    errors = []
    for setting in SETTINGS.values():
        try:
            setattr(cfg, setting.key, setting.parse_raw(os.getenv(setting.key)))
        except ValueError as exc:
            errors.append(f"{setting.key} {exc}")
    errors.extend(_ENV_PROBLEMS.values())
    if not TOKEN:
        errors.append("DISCORD_BOT_TOKEN is missing")
    if not MASTER_PASSWORD:
        errors.append("MASTER_PASSWORD is missing")
    if not OWNER_USER_ID and "OWNER_USER_ID" not in _ENV_PROBLEMS:
        errors.append("OWNER_USER_ID is missing")
    return errors or config_problems(cfg)


def display_value(value: Any) -> str:
    """A setting's value as /config shows it."""
    return "(not set)" if value in (None, "") else str(value)
