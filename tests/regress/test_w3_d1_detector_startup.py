"""W3-D1, verify round 1: the language detector is built once at startup in a thread (setup_hook, before login), never
on the event loop; until it exists, detection skips (returns None) rather than load models on the loop."""
import threading

from translatebot import text
from translatebot.config import cfg


async def test_setup_hook_builds_the_detector_in_a_thread(make_bot, monkeypatch):
    bot = make_bot()
    threads = []
    monkeypatch.setattr("translatebot.bot.core.build_language_detector",
                        lambda: threads.append(threading.current_thread()))

    async def no_sync():
        pass

    monkeypatch.setattr(bot, "_sync_commands", no_sync)
    monkeypatch.setattr(bot, "_spawn", lambda coroutine: coroutine.close())
    await bot.setup_hook()
    assert len(threads) == 1 and threads[0] is not threading.main_thread()


def test_detection_skips_until_the_detector_is_built(monkeypatch):
    french = "bonjour tout le monde, comment allez-vous aujourd'hui ?"
    assert detect(french) == "fr"
    monkeypatch.setattr(text, "_DETECTOR", {})
    assert detect(french) is None
    text.build_language_detector()
    assert detect(french) == "fr"


def detect(message):
    return text.detect_foreign_language(message, cfg)
