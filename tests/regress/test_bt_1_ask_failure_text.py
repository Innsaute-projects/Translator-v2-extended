"""BH-BT-1: the /ask failure reply is the fixed text, whatever the exception said."""
from translatebot.api.client import TranslationAPIClient
from translatebot.api.keys import ApiKeyStore


async def test_failure_reply_is_fixed_text(data_dir, monkeypatch):
    client = TranslationAPIClient(ApiKeyStore(), lambda text: None)

    async def boom(*args, **kwargs):
        raise RuntimeError("secret-host.internal:8443 refused")
    monkeypatch.setattr(client, "complete", boom)
    assert (await client.chat("p", "s", [])).text == "⚠️ Request failed. The details are in the bot's log."
