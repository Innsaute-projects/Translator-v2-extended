"""BH-TX-3: a nan Retry-After (built by hand, bypassing the header parser) is treated as no wait."""
import time

from translatebot.api.client import TranslationAPIClient
from translatebot.api.keys import ApiKeyStore
from translatebot.api.parsing import APIError


async def test_nan_retry_after_falls_back_to_the_backoff(data_dir):
    client = TranslationAPIClient(ApiKeyStore(), lambda text: None)
    key = client.keys.keys[0]
    await client._record_failure(key, APIError("HTTP 429", 429, float("nan")))
    assert round(key.cooldown_until - time.monotonic()) == 60
