import resource, sys
from lingua import Language, LanguageDetectorBuilder
def rss(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
mode = sys.argv[1]
base = rss()
langs = [l for l in Language.all() if l.name != mode] if mode not in ("all", "none", "lazy") else list(Language.all())
if mode == "none":
    print(f"none {base:.0f}"); sys.exit()
b = LanguageDetectorBuilder.from_languages(*langs)
if "lowacc" in sys.argv: b = b.with_low_accuracy_mode()
if mode not in ("lazy",) and "lowacc" not in sys.argv:
    b = b.with_preloaded_language_models()
d = b.build()
sys.path.insert(0, ".")
from corpus import ENGLISH, FOREIGN
for t in ENGLISH + [l for v in FOREIGN.values() for l in v]:
    d.compute_language_confidence_values(t)
print(f"{mode} base {base:.0f} MB, with detector {rss():.0f} MB, languages {len(langs)}")
