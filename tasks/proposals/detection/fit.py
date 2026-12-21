"""Benchmark language detection and fit the weights of text._foreign_score (task 47).

    python tasks/proposals/detection/fit.py <folder>     about 10 s, 8 processes; needs lingua, wordfreq and numpy (which
                                                         the bot's .venv lacks: use a venv of its own)

<folder>/<language>/{train,test}.jsonl: public tweets, for english french german italian portuguese spanish hindi arabic, from
https://huggingface.co/datasets/cardiffnlp/tweet_sentiment_multilingual/resolve/main/data/<language>/<train|test>.jsonl
(Hindi lines mix Hinglish and plain English, so they are left out of the fit and the tables.) lines.json: chat lines written
for the test: "swarm" by 26 Haiku agents, "hard" by the orchestrator (short slang, names); corpus.py: chat lines ("chat").

It reads text.py as a file and runs only its detection part, with the config import replaced: the package itself is never
imported, so no .env or data/ is touched."""
import html
import json
import random
import re
import sys
import types
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from corpus import ENGLISH, FOREIGN  # noqa: E402

NAMES = {"english": "en", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt", "spanish": "es",
         "hindi": "hi", "arabic": "ar"}
TARGETS = ["en", "es", "fr", "de", "pt", "it"]
CONFIG = '''
from lingua import Language
class GuildSettings: pass
_BY = {l.iso_code_639_1.name.lower(): l for l in Language.all()}
def lingua_languages(code): return frozenset({_BY[code]})
def normalize_language(code): return {"zh": "zh-cn", "nb": "no", "nn": "no"}.get(code, code)
'''


def detection_module():
    source = (HERE.parents[2] / "translatebot" / "text.py").read_text(encoding="utf-8").split("def _emoji_key(")[0]
    start = source.index("from translatebot.config import")
    module = types.ModuleType("detection")
    exec(source[:start] + CONFIG + source[source.index(")\n", start) + 2:], module.__dict__)
    return module


def start():
    global N
    N = detection_module()
    N.build_language_detector()


def lines(folder):
    """(text, language, source): tweets cut to 1-7 words, then the chat lines."""
    rnd, out, seen = random.Random(7), [], set()
    for name, lang in NAMES.items():
        for split in ("train", "test"):
            tweets = [json.loads(line)["text"] for line in open(folder / name / f"{split}.jsonl", encoding="utf-8")]
            rnd.shuffle(tweets)
            limit, count = {"en": 2400, "hi": 150, "ar": 150}.get(lang, 500), 0
            for tweet in tweets:
                words = re.sub(r"https?\S*|@\w+|#\w+|\bRT\b|\\\S+", " ", html.unescape(tweet)).split()
                words = [word for word in words if any(ch.isalpha() for ch in word)]
                size = rnd.choice([1, 2, 2, 3, 3, 4, 4, 5, 6, 7])
                if len(words) < size + 1:
                    continue
                first = rnd.randrange(0, len(words) - size + 1)
                text = " ".join(words[first:first + size])
                if (text, lang) in seen:
                    continue
                seen.add((text, lang))
                out.append((text, lang, split))
                count += 1
                if count >= limit:
                    break
    out += [(text, "en", "chat") for text in ENGLISH]
    out += [(text, lang.split("-")[0], "chat") for lang, texts in FOREIGN.items() for text in texts]
    out += [(o["text"], o["lang"], o["src"]) for o in json.load(open(HERE / "lines.json", encoding="utf-8"))]
    return [line for line in out if line[1] != "hi" or line[2] not in ("train", "test")]


def is_short(text):
    cleaned = N._clean_for_detection(text)
    return len(cleaned) < 8 and len(N._CJK_RE.findall(cleaned)) < N._CJK_MIN_CHARACTERS


def verdict(job):
    text, target, sensitivity = job
    settings = types.SimpleNamespace(TARGET_LANGUAGE=target, MIN_TEXT_LENGTH=8, DETECTION_SENSITIVITY=sensitivity)
    return N.detect_foreign_language(text, settings) is not None, is_short(text)


def features(text):
    """For each target, what _foreign_score weighs (found by giving it one weight at a time), or None if it isn't asked."""
    cleaned = N._clean_for_detection(text)
    if is_short(text) or not any(ch.isalpha() for ch in cleaned) or N._is_shorthand(cleaned):
        return None
    sample = N._without_shorthand(cleaned)
    words = N._words(sample)
    confidences = {value.language.iso_code_639_1.name.lower(): value.value
                   for value in N._language_detector().compute_language_confidence_values(sample) if value.value > 0}
    weights = ["_SCORE_CONFIDENCE", "_SCORE_TOP", "_SCORE_TARGET_WORDS", "_SCORE_OTHER_WORDS", "_SCORE_UNKNOWN_WORDS"]
    saved, rows = {key: getattr(N, key) for key in weights + ["_SCORE_OFFSET"]}, {}
    for target in TARGETS:
        if target in confidences and words:
            rows[target] = []
            for one in weights:
                vars(N).update({key: float(key == one) for key in saved})
                rows[target].append(N._foreign_score(words, target, confidences))
    vars(N).update(saved)
    return rows


def fit(rows):
    """Logistic regression over all targets (each target's own and other lines weighing the same), by Newton's method."""
    import numpy as np
    xs, ys, ws = [], [], []
    for target in TARGETS:
        own = sum(lang == target for _, lang in rows)
        for row, lang in rows:
            if target in row:
                xs.append(row[target] + [1.0])
                ys.append(lang != target)
                ws.append(1 / own if lang == target else 1 / (len(rows) - own))
    x, y, w = np.array(xs), np.array(ys, float), np.array(ws)
    w *= len(w) / w.sum()
    ridge, beta = np.diag([1.0] * 5 + [0.0]), np.zeros(6)
    for _ in range(30):
        p = 1 / (1 + np.exp(-x @ beta))
        beta -= np.linalg.solve((x.T * (w * p * (1 - p))) @ x + ridge, x.T @ (w * (p - y)) + ridge @ beta)
    scores = sorted((sum(a * b for a, b in zip(beta, row["en"])) for row, lang in rows if lang == "en" and "en" in row),
                    reverse=True)
    print("fitted weights", [round(float(b), 2) for b in beta[:5]],
          "| offset for 9 wrong of the English train lines", round(float(-(scores[8] + scores[9]) / 2), 2),
          "| for 4:", round(float(-(scores[3] + scores[4]) / 2), 2))


if __name__ == "__main__":
    data = lines(Path(sys.argv[1]))
    with Pool(8, start) as pool:
        train = [(text, lang) for text, lang, source in data if source == "train"]
        rows = pool.map(features, [text for text, _ in train], chunksize=100)
        fit([(row, lang) for row, (_, lang) in zip(rows, train) if row is not None])
        print("target, sensitivity: wrong / missed per source, 8+ characters then shorter")
        for target, sensitivity in [("en", 0), ("en", -1), ("en", 1)] + [(t, 0) for t in TARGETS[1:]]:
            result, cells = pool.map(verdict, [(text, target, sensitivity) for text, _, _ in data], chunksize=100), []
            for source in ("train", "test", "chat swarm", "hard"):
                for want_short in (False, True):
                    chosen = [(lang == target, foreign) for (_, lang, src), (foreign, short) in zip(data, result)
                              if src in source.split() and short == want_short]
                    if len(chosen) > 20:
                        own = [foreign for is_own, foreign in chosen if is_own]
                        other = [foreign for is_own, foreign in chosen if not is_own]
                        cells.append(f"{source} {'short' if want_short else '8+'} "
                                     f"{sum(own)}/{len(own)} {len(other) - sum(other)}/{len(other)}")
            print(target, sensitivity, " | ".join(cells), flush=True)
