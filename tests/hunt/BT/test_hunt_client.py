"""Bug hunt BT (task 12): translatebot/api/client.py. See tasks/findings/BT.md."""
import pytest

from translatebot.api.client import TranslationAPIClient
from translatebot.api.keys import ApiKey, ApiKeyStore
from translatebot.config import cfg

CLOSED_PORT = "http://127.0.0.1:9/v1/chat/completions"  # nothing listens here: aiohttp names host and port


class _Alerts(list):
    async def __call__(self, text):
        self.append(text)


@pytest.fixture
def closed_client(data_dir):
    """A client whose only key points at a closed local port (a connection error, no network)."""
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    store = ApiKeyStore()
    store.keys = [ApiKey("k1", CLOSED_PORT, "secret", "m", interval=0.0)]
    return TranslationAPIClient(store, _Alerts())


@pytest.mark.finding("BH-BT-1")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-1")
async def test_ask_failure_reply_does_not_show_the_endpoint(closed_client):
    reply = await closed_client.chat("hello", "system", [])
    assert reply.startswith("⚠️")
    assert "127.0.0.1" not in reply and ":9" not in reply


async def test_ask_failure_is_still_a_warning_reply_and_cools_the_key(closed_client):
    reply = await closed_client.chat("hello", "system", [])
    [key] = closed_client.keys.keys
    assert reply.startswith("⚠️ Request failed")
    assert key.failures == 1 and key.calls == 1 and not key.busy
