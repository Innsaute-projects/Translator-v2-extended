"""Shared pytest fixtures from task 4. tests/conftest.py star-imports this file, so they work in every test folder.

- fake_model:   a running FakeModel (local OpenAI-style server); fails the test if it got an unscripted request.
- fake_discord: a FakeDiscord holding the standard world (mirrors fixtures/data); no bot attached yet.
- flow_bot:     make_bot() attached to both: keys point at fake_model with interval 0, BATCH_WINDOW_SECONDS 0.01,
                API_CALL_INTERVAL_SECONDS 0, setup_hook run (dispatcher live). Closed afterwards, every task it began
                cancelled before fake_model stops.
"""
import pytest

from fakes.model import FakeModel
from fakes.world import FakeDiscord

__all__ = ["fake_model", "fake_discord", "flow_bot"]


@pytest.fixture
async def fake_model():
    model = await FakeModel().start()
    yield model
    await model.stop()
    if model.strict and model.unexpected:
        pytest.fail(f"fake model got {len(model.unexpected)} unscripted request(s); first: {model.unexpected[0].user[:300]}")


@pytest.fixture
def fake_discord():
    return FakeDiscord().standard()


@pytest.fixture
async def flow_bot(make_bot, fake_discord, fake_model):
    from translatebot.config import cfg
    cfg.BATCH_WINDOW_SECONDS = 0.01  # cfg is restored after every test by tests/conftest.py
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    bot = make_bot()
    fake_discord.attach(bot, model=fake_model)
    fake_model.attach(bot, interval=0.0)
    await fake_discord.start()
    yield bot
    await fake_discord.stop()
