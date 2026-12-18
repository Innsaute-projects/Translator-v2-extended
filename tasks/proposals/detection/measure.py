"""Compare detectors on corpus.py. Usage: measure.py <config>  (prints one JSON line).
The pre-filters copy the bot's (text.py): min length 8 after cleaning, letters required, shorthand skipped."""
import json
import re
import resource
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from corpus import ENGLISH, FOREIGN  # noqa: E402

SHORTHAND = {"gg", "wp", "ez", "afk", "lol", "lmao", "wtf", "ty", "thx", "np", "gl", "xd", "hf", "brb", "gtg", "ggwp",
             "mb", "ns", "tyvm", "tyty", "pls", "plz", "ok", "k", "yes", "no", "nice", "rip", "omg", "omw", "idk", "imo",
             "imho", "btw", "asap", "fyi", "irl", "rn", "smh", "tbh", "tbf", "wyd", "wbu", "cya", "gn", "gm", "ga", "n1",
             "nt", "rq", "re", "dc", "ping"}
MIN_LEN = int(sys.argv[2]) if len(sys.argv) > 2 else 8


def prefiltered(text):
    """True when the bot would not even run detection (too short, no letters, shorthand)."""
    if len(text) < MIN_LEN or not any(c.isalpha() for c in text):
        return True
    words = re.findall(r"\w+(?:'\w+)*", text)
    return not words or sum(w.lower() in SHORTHAND for w in words) >= max(1, len(words) * 0.75)


def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


config = sys.argv[1]
base_rss = rss_mb()
t0 = time.perf_counter()
if config == "langdetect":
    from langdetect import DetectorFactory, LangDetectException, detect_langs
    DetectorFactory.seed = 0

    def detect(text):  # (code or None if English/unsure)
        try:
            top = max(detect_langs(text), key=lambda p: p.prob)
        except LangDetectException:
            return None
        return None if top.lang == "en" or top.prob < 0.6 else top.lang
else:
    from lingua import IsoCode639_1, Language, LanguageDetectorBuilder
    parts = config.split(":")  # kind:accuracy:threshold[:min_relative_distance]
    kind, accuracy, threshold = parts[:3]
    distance = float(parts[3]) if len(parts) > 3 else 0.0
    if kind in ("all", "en", "both", "both-strip"):
        builder = LanguageDetectorBuilder.from_all_languages()
    else:
        codes = ["en", "es", "fr", "de", "pt", "it", "id", "tl", "ru", "tr", "nl", "pl", "vi", "ja", "ko", "zh", "ar"]
        builder = LanguageDetectorBuilder.from_iso_codes_639_1(*[getattr(IsoCode639_1, c.upper()) for c in codes])
    if accuracy == "low":
        builder = builder.with_low_accuracy_mode()
    builder = builder.with_preloaded_language_models()
    if distance:
        builder = builder.with_minimum_relative_distance(distance)
    detector = builder.build()
    threshold = float(threshold)

    def detect(text):
        if kind in ("both", "both-strip"):  # foreign: top language isn't English AND English is unlikely
            if kind == "both-strip":
                text = " ".join(w for w in text.split() if w.lower().strip(".,!?") not in SHORTHAND) or text
            language = detector.detect_language_of(text)
            if language is None or language == Language.ENGLISH:
                return None
            if detector.compute_language_confidence(text, Language.ENGLISH) >= threshold:
                return None
            return language.iso_code_639_1.name.lower()
        if kind == "en":  # foreign when the text is unlikely to be English, whatever else it might be
            if detector.compute_language_confidence(text, Language.ENGLISH) >= threshold:
                return None
            language = detector.detect_language_of(text)
            return language.iso_code_639_1.name.lower() if language else "unknown"
        language = detector.detect_language_of(text)  # None when the top two are closer than the distance
        if language is None or language == Language.ENGLISH:
            return None
        if threshold and detector.compute_language_confidence(text, language) < threshold:
            return None
        return language.iso_code_639_1.name.lower()
load_s = time.perf_counter() - t0
load_rss = rss_mb()

t1 = time.perf_counter()
n = 0
english_wrong = []
english_checked = 0
for line in ENGLISH:
    if prefiltered(line):
        continue
    english_checked += 1
    n += 1
    got = detect(line)
    if got:
        english_wrong.append(f"{line} -> {got}")
foreign = {}
for lang, lines in FOREIGN.items():
    caught = exact = dropped = 0
    misses = []
    for line in lines:
        if prefiltered(line):
            dropped += 1
            misses.append(f"{line} (filtered)")
            continue
        n += 1
        got = detect(line)
        if got:
            caught += 1
            exact += got == lang.split("-")[0]
            if got != lang.split("-")[0]:
                misses.append(f"{line} -> {got}")
        else:
            misses.append(f"{line} -> not foreign")
    foreign[lang] = {"lines": len(lines), "caught": caught, "exact": exact, "filtered": dropped, "misses": misses}
per_ms = (time.perf_counter() - t1) / max(n, 1) * 1000
print(json.dumps({"config": config, "min_len": MIN_LEN, "english_checked": english_checked,
                  "english_wrong": english_wrong, "foreign": foreign, "load_s": round(load_s, 2),
                  "rss_base_mb": round(base_rss), "rss_mb": round(rss_mb()), "rss_after_load_mb": round(load_rss),
                  "ms_per_message": round(per_ms, 2)}, ensure_ascii=False))
