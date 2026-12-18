"""Pins for translatebot/api/client.py (task 8): current behaviour of TranslationAPIClient, odd results included."""
import asyncio
import json
import time

import pytest

from translatebot.api.client import ChatReply, TranslationAPIClient
from translatebot.api.keys import ApiKey, ApiKeyStore
from translatebot.api.parsing import APIError, TranslationItem
from translatebot.context import ContextMessage
from translatebot.config import MAX_COOLDOWN_WAIT
from translatebot.config import cfg


def _key(name, **fields):
    return ApiKey(name, "http://127.0.0.1:9/v1/chat/completions", f"secret-{name}", "m", **fields)


class _Alerts(list):
    async def __call__(self, text):
        self.append(text)


@pytest.fixture
def client(data_dir):
    """A client over an empty key store (no network); add keys with client.keys.keys.append()."""
    store = ApiKeyStore()
    store.keys = []
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    return TranslationAPIClient(store, _Alerts())


@pytest.fixture
def model_client(data_dir, fake_model):
    """A client whose two fixture keys (test-key-1, test-key-2) point at the fake model, interval 0."""
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    store = ApiKeyStore()
    for key in store.keys:
        key.url, key.interval = fake_model.endpoint, 0.0
    return TranslationAPIClient(store, _Alerts())


# --- acquire / release ---

async def test_acquire_returns_none_without_usable_keys(client):
    assert await client.acquire() is None
    client.keys.keys.append(_key("a", disabled_reason="HTTP 401"))
    assert await client.acquire() is None
    client.keys.keys.append(_key("b"))
    assert await client.acquire(tried={"b"}) is None


async def test_acquire_claims_the_soonest_ready_key_and_release_frees_it(client):
    a, b = _key("a", finished_at=time.monotonic() - 1, interval=0.5), _key("b")
    client.keys.keys += [a, b]
    claimed = await client.acquire()
    assert claimed is b and b.busy and not a.busy
    await client.release(b)
    assert not b.busy and b.finished_at > 0


async def test_release_unused_keeps_finished_at(client):
    a = _key("a")
    client.keys.keys.append(a)
    await client.acquire()
    await client.release(a, used=False)
    assert (a.busy, a.finished_at) == (False, float("-inf"))


async def test_acquire_gives_up_when_every_idle_key_cools_down_too_long(client):
    a = _key("a", cooldown_until=time.monotonic() + MAX_COOLDOWN_WAIT + 5)
    client.keys.keys.append(a)
    assert await client.acquire() is None
    assert not a.busy


async def test_acquire_waits_for_a_busy_key_until_released(client):
    a = _key("a")
    client.keys.keys.append(a)
    assert await client.acquire() is a
    waiter = asyncio.create_task(client.acquire())
    await asyncio.sleep(0.02)
    assert not waiter.done()
    await client.release(a, used=False)
    assert await asyncio.wait_for(waiter, 1) is a


async def test_acquire_waits_for_short_cooldown(client):
    a = _key("a", cooldown_until=time.monotonic() + 0.05)
    client.keys.keys.append(a)
    started = time.monotonic()
    assert await client.acquire() is a
    assert time.monotonic() - started >= 0.04


async def test_acquire_spaces_call_starts_by_the_global_interval(client):
    cfg.API_CALL_INTERVAL_SECONDS = 0.05
    a, b = _key("a"), _key("b")
    client.keys.keys += [a, b]
    started = time.monotonic()
    first, second = await client.acquire(), await client.acquire()
    assert {first.name, second.name} == {"a", "b"}
    assert time.monotonic() - started >= 0.04


async def test_keys_changed_wakes_a_waiter(client):
    client.keys.keys.append(_key("busy", busy=True))
    waiter = asyncio.create_task(client.acquire())
    await asyncio.sleep(0.01)
    assert not waiter.done()
    fresh = _key("fresh")
    client.keys.keys.append(fresh)
    await client.keys_changed()
    assert await asyncio.wait_for(waiter, 1) is fresh


# --- complete / _request against the fake model ---

async def test_complete_success_sends_payload_and_resets_strikes(model_client, fake_model):
    fake_model.reply("hi there")
    key1 = model_client.keys.keys[0]
    key1.strikes, key1.alerted = 3, True
    cfg.ENABLE_REASONING, cfg.REASONING_EFFORT = True, "medium"
    content = await model_client.complete([{"role": "user", "content": "x"}], temperature=0.3)
    assert content == "hi there"
    [request] = fake_model.requests
    assert request.body == {"model": "test-model", "temperature": 0.3, "messages": [{"role": "user", "content": "x"}],
                            "reasoning": {"effort": "medium", "exclude": True}}
    assert request.api_key == "test-key-1"
    assert (key1.calls, key1.strikes, key1.alerted, key1.busy) == (1, 0, False, False)
    assert key1.finished_at > 0


async def test_request_without_reasoning_or_api_key(model_client, fake_model):
    fake_model.reply("ok")
    cfg.ENABLE_REASONING = False
    key1 = model_client.keys.keys[0]
    key1.api_key = ""
    await model_client.complete([{"role": "user", "content": "x"}], temperature=0.2)
    [request] = fake_model.requests
    assert "reasoning" not in request.body and "Authorization" not in request.headers


async def test_null_content_is_empty_string(model_client, fake_model):
    fake_model.reply(body=json.dumps({"choices": [{"message": {"content": None}}]}))
    assert await model_client.complete([], temperature=0.2) == ""


async def test_unexpected_shape_fails_over_then_raises_last_error(model_client, fake_model):
    fake_model.reply(body=json.dumps({"nope": 1}))
    fake_model.reply(body=json.dumps({"choices": []}))
    with pytest.raises(APIError, match="unexpected response shape"):
        await model_client.complete([], temperature=0.2)
    key1, key2 = model_client.keys.keys
    assert [r.api_key for r in fake_model.requests] == ["test-key-1", "test-key-2"]
    assert (key1.failures, key1.last_error, key2.last_error) == (1, "unexpected response shape", "unexpected response shape")
    assert 25 < key1.cooldown_until - time.monotonic() <= 30  # ERROR_COOLDOWN
    assert key1.strikes == 0


async def test_non_json_200_is_a_failure(model_client, fake_model):
    fake_model.reply(body="not json")
    fake_model.reply("fine")
    assert await model_client.complete([], temperature=0.2) == "fine"
    assert model_client.keys.keys[0].failures == 1
    assert model_client.keys.keys[0].last_error.startswith("Expecting value")


async def test_http_500_cools_down_and_fails_over(model_client, fake_model):
    fake_model.reply(status=500)
    fake_model.reply("second")
    assert await model_client.complete([], temperature=0.2) == "second"
    key1 = model_client.keys.keys[0]
    assert (key1.last_error, key1.strikes, key1.disabled_reason) == ("HTTP 500", 0, "")


async def test_given_key_is_used_first(model_client, fake_model):
    fake_model.reply("x")
    key2 = model_client.keys.keys[1]
    key2.busy = True  # claimed by the caller
    await model_client.complete([], temperature=0.2, key=key2)
    assert fake_model.requests[0].api_key == "test-key-2" and not key2.busy


async def test_401_disables_the_key_and_alerts(model_client, fake_model):
    fake_model.reply(status=401)
    fake_model.reply("ok")
    assert await model_client.complete([], temperature=0.2) == "ok"
    key1 = model_client.keys.keys[0]
    assert key1.disabled_reason == "HTTP 401" and key1.cooldown_until == 0.0
    assert model_client.on_alert == [
        "🔑 API key `key1` was rejected (HTTP 401) and has been disabled. Remove and re-add it with `/apikey`."]


async def test_403_on_every_key_raises_last_error(model_client, fake_model):
    fake_model.reply(status=403, times=2)
    with pytest.raises(APIError) as info:
        await model_client.complete([], temperature=0.2)
    assert (str(info.value), info.value.status) == ("HTTP 403", 403)
    assert [k.disabled_reason for k in model_client.keys.keys] == ["HTTP 403", "HTTP 403"]
    assert len(model_client.on_alert) == 2
    assert await model_client.acquire() is None


async def test_429_backoff_doubles_and_alerts_once_at_the_cap(model_client):
    key = model_client.keys.keys[0]
    cooldowns = []
    for _ in range(6):
        await model_client._record_failure(key, APIError("HTTP 429", 429, None))
        cooldowns.append(round(key.cooldown_until - time.monotonic()))
    assert cooldowns == [60, 120, 240, 480, 600, 600]
    assert key.strikes == 6 and key.failures == 6
    assert model_client.on_alert == [
        "🔑 API key `key1` keeps getting rate-limited and has probably hit its limit. It's cooling down for 10 min at a time."]


async def test_429_retry_after_wins_when_longer(model_client):
    key = model_client.keys.keys[0]
    await model_client._record_failure(key, APIError("HTTP 429", 429, 300.0))
    assert round(key.cooldown_until - time.monotonic()) == 300
    assert not key.alerted


async def test_429_retry_after_is_capped_at_the_maximum_cooldown(model_client):
    key = model_client.keys.keys[0]
    await model_client._record_failure(key, APIError("HTTP 429", 429, 900.0))
    assert round(key.cooldown_until - time.monotonic()) == 600
    assert key.alerted and "10 min" in model_client.on_alert[0]


async def test_timeout_error_text(model_client):
    key = model_client.keys.keys[0]
    await model_client._record_failure(key, asyncio.TimeoutError())
    assert key.last_error == "timed out"
    await model_client._record_failure(key, ValueError("x" * 300))
    assert key.last_error == "x" * 200


# --- translate_batch / translate_single / chat ---

async def test_translate_batch_payload_and_parse(model_client, fake_model):
    # Task 37 (P5, P8): one transcript per channel; a counted gap line where nothing shows the two are neighbours.
    fake_model.translations("Hello", "Hi", source="de")
    items = [TranslationItem("Hallo", author="Ana/ana.k", context=(ContextMessage(1, "Ben", "ctx"),), message_id=2,
                             channel_id=9, channel="general", server="Alpha"),
             TranslationItem("Servus", author="Ben", message_id=10, channel_id=9, channel="general", server="Alpha",
                             earlier_ids=(1, 2, 5, 6, 7, 8))]  # 5-8 lie between the two: 4 left out
    results = await model_client.translate_batch(items, "en", ["Kirito"], personality="", max_context=5)
    assert [(r.translation, r.source_language) for r in results] == [("Hello", "de"), ("Hi", "de")]
    [request] = fake_model.requests
    assert request.payload == {"server": "Alpha", "channels": [{"name": "general", "transcript": [
        {"author": "Ben", "text": "ctx"}, {"id": 0, "author": "Ana/ana.k", "text": "Hallo"}, "... 4 more messages ...",
        {"id": 1, "author": "Ben", "text": "Servus"}]}]}
    assert request.body["temperature"] == 0.2 and "Kirito" in request.system


async def test_translate_batch_failure_gives_failed_results(model_client, fake_model):
    fake_model.reply(status=500, times=2)
    results = await model_client.translate_batch([TranslationItem("a"), TranslationItem("b")], "en", None, personality="",
                                                 max_context=5)
    assert [(r.translation, r.failed) for r in results] == [("", True), ("", True)]


async def test_translate_single_paths(model_client, fake_model):
    fake_model.reply("SKIP")
    skipped = await model_client.translate_single(TranslationItem("Hello"), "en", None, personality="", max_context=5)
    assert (skipped.translation, skipped.skipped) == ("Hello", True)

    fake_model.reply_json([1, {"translation": "Hi", "source_language": "de", "answer": "A"}])
    item = TranslationItem("Hallo", author="Ana", context=(ContextMessage(1, "Ben", "c"),), message_id=2, channel="general",
                           server="Alpha")
    listed = await model_client.translate_single(item, "en", None, query="q?", personality="", max_context=5)
    assert (listed.translation, listed.answer) == ("Hi", "A")
    assert fake_model.requests[-1].payload == {"server": "Alpha", "channel": "general", "transcript": [
        {"author": "Ben", "text": "c"}, {"id": 0, "author": "Ana", "text": "Hallo"}], "query": "q?"}

    fake_model.reply("garbage")
    garbage = await model_client.translate_single(TranslationItem("Hallo"), "en", None, personality="", max_context=5)
    assert (garbage.translation, garbage.failed) == ("", True)

    fake_model.reply(status=500, times=2)
    failed = await model_client.translate_single(TranslationItem("Hallo"), "en", None, personality="", max_context=5)
    assert failed.failed


async def test_translate_single_truncates_query(model_client, fake_model):
    fake_model.reply_json({"translation": "Hi", "source_language": "de"})
    await model_client.translate_single(TranslationItem("Hallo"), "en", None, query="q" * 600, personality="",
                                        max_context=5)
    assert fake_model.requests[0].payload["query"] == "q" * 497 + "..."


async def test_chat_keeps_recent_history_within_budget(model_client, fake_model):
    cfg.MAX_CONTEXT_TOKENS = 200  # budget = max(500, 800 - len(system) - len(prompt)) = 500 here
    fake_model.reply("  answer  ")
    history = [{"role": "user", "content": "a" * 300}, {"role": "assistant", "content": "b" * 300},
               {"role": "user", "content": "c" * 200}]
    reply = await model_client.chat("question", "sys", history)
    assert reply == ChatReply("answer", failed=False)
    request = fake_model.requests[0]
    assert [m["content"][:1] for m in request.messages] == ["s", "b", "c", "q"]
    assert request.body["temperature"] == 0.7


async def test_chat_budget_minimum_and_exact_fit(model_client, fake_model):
    cfg.MAX_CONTEXT_TOKENS = 1
    fake_model.reply("x")
    history = [{"role": "user", "content": "a" * 250}, {"role": "user", "content": "b" * 250}]
    await model_client.chat("p", "s", history)
    assert len(fake_model.requests[0].messages) == 4  # 500 used == budget 500: both kept


async def test_chat_errors(model_client, fake_model):
    fake_model.reply("   ")
    assert await model_client.chat("p", "s", []) == ChatReply("⚠️ Empty response from the model.", failed=True)
    fake_model.reply(status=500, times=2)
    assert await model_client.chat("p", "s", []) == ChatReply("⚠️ Request failed. The details are in the bot's log.",
                                                              failed=True)


async def test_chat_timeout_message(model_client, monkeypatch):
    async def timeout(*args, **kwargs):
        raise asyncio.TimeoutError()
    monkeypatch.setattr(model_client, "complete", timeout)
    assert await model_client.chat("p", "s", []) == ChatReply("⚠️ Request timed out. Try again in a moment.", failed=True)


async def test_chat_truncates_prompt(model_client, monkeypatch):
    seen = []

    async def complete(messages, temperature):
        seen.append(messages)
        return "ok"
    monkeypatch.setattr(model_client, "complete", complete)
    from translatebot.config import MAX_INPUT_CHARS
    await model_client.chat("p" * (MAX_INPUT_CHARS + 10), "s", [])
    assert len(seen[0][-1]["content"]) == MAX_INPUT_CHARS
