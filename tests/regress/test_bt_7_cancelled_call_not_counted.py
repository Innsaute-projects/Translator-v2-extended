"""BH-BT-7: `on_sent` fires only for a call that reached the API; one cancelled while waiting for a key counts nothing."""
import asyncio

from translatebot.api.client import TranslationAPIClient
from translatebot.api.parsing import TranslationItem
from translatebot.api.keys import ApiKeyStore
from translatebot.config import cfg


async def test_call_cancelled_while_waiting_for_a_key_is_not_counted(data_dir, fake_model):
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    store = ApiKeyStore()
    for key in store.keys:
        key.url, key.interval, key.busy = fake_model.endpoint, 0.0, True  # every key busy: acquire() waits
    client = TranslationAPIClient(store, lambda text: None)
    sent = []
    task = asyncio.create_task(client.translate_single(TranslationItem("Hallo"), "en", [], personality="", max_context=5,
                                                    on_sent=lambda: sent.append(1)))
    await asyncio.sleep(0.05)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    assert sent == [] and fake_model.requests == []
