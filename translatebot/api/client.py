"""Translation API client: sends batches to the model endpoint, with retries and rate-limit cooldowns."""

import asyncio
import json
import time
from typing import Any, Awaitable, Callable, Collection, Dict, List, NamedTuple, Optional, Set, Tuple

import aiohttp

from translatebot.config import (
    logger, CHARS_PER_TOKEN, MAX_INPUT_CHARS, cfg, ERROR_COOLDOWN, RATE_LIMIT_COOLDOWN, MAX_RATE_LIMIT_COOLDOWN,
    MAX_COOLDOWN_WAIT, API_TIMEOUT_SECONDS, TRANSLATION_TEMPERATURE, ASK_TEMPERATURE, MIN_ASK_HISTORY_CHARS,
)
from translatebot.text import _truncate
from translatebot.prompts import BATCH_PROMPT, SINGLE_PROMPT, render_prompt
from translatebot.cache import TranslationResult
from translatebot.api.parsing import (
    TranslationItem, _prompt_budget, APIError, _retry_after, _extract_json, _result_from_entry, _is_whole_skip, _parse_batch,
    batch_payload, single_payload,
)
from translatebot.api.keys import ApiKey, ApiKeyStore


def _log_request_failure(exc: Exception) -> None:
    """Log why a request failed on every key (timeouts and API errors briefly, anything else with a traceback)."""
    if isinstance(exc, asyncio.TimeoutError):
        logger.error("API request timed out on every available key")
    elif isinstance(exc, APIError):
        logger.error("API request failed on every available key: %s", exc)
    else:
        logger.exception("API request failed: %s", exc)


class NoKeyAvailable(APIError):
    """No API key could be claimed, so no request was sent."""


class ChatReply(NamedTuple):
    """What /ask shows: the model's answer, or (`failed`) the warning to show instead of one."""
    text: str
    failed: bool = False


class TranslationAPIClient:
    """Spreads calls across the configured API keys.

    Each key makes one call at a time and waits its own `interval` after the previous call finished.
    Across all keys, calls start at least API_CALL_INTERVAL_SECONDS apart. A failed call moves on to
    the next key; failing keys cool down, and keys rejected with 401/403 are disabled.
    """

    def __init__(self, keys: ApiKeyStore, on_alert: Callable[[str], Awaitable[Any]]):
        self.keys = keys
        self.on_alert = on_alert
        self._changed = asyncio.Condition()
        self._next_start = 0.0
        self._session: Optional[aiohttp.ClientSession] = None  # one HTTP session for every call (see _http)
        self._closed = False

    def _http(self) -> aiohttp.ClientSession:
        """The client's HTTP session, created on first use (so connections to the endpoints are reused). Raises
        APIError once the client is closed: no session is opened again."""
        if self._closed:
            raise APIError("the API client is closed")
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS))
        return self._session

    async def close(self) -> None:
        """Close the HTTP session (at shutdown). Calls made afterwards fail without sending anything."""
        self._closed = True
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def keys_changed(self) -> None:
        """Wake callers waiting in acquire() after keys were added or removed."""
        async with self._changed:
            self._changed.notify_all()

    async def acquire(self, tried: Collection[str] = ()) -> Optional[ApiKey]:
        """Wait for the key that can start a call soonest and claim it. None if no key is usable soon."""
        async with self._changed:
            while True:
                usable = [k for k in self.keys.keys if not k.disabled_reason and k.name not in tried]
                if not usable:
                    return None
                idle = [k for k in usable if not k.busy]
                if not idle:
                    await self._changed.wait()
                    continue
                best = min(idle, key=ApiKey.ready_at)
                now = time.monotonic()
                # Give up rather than wait out a long cooldown, unless a busy key may free up sooner.
                if best.cooldown_until - now > MAX_COOLDOWN_WAIT and len(idle) == len(usable):
                    return None
                start = max(best.ready_at(), self._next_start)
                if start > now:
                    await self._wait_for_change(timeout=start - now)
                    continue
                best.busy = True
                self._next_start = now + cfg.API_CALL_INTERVAL_SECONDS
                return best

    async def _wait_for_change(self, timeout: float) -> None:
        """Inside `async with self._changed`: wait until the keys change or `timeout` seconds pass."""
        try:
            await asyncio.wait_for(self._changed.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            pass

    async def release(self, key: ApiKey, used: bool = True) -> None:
        """Free a claimed key. A key that never made its call keeps its previous `finished_at`."""
        async with self._changed:
            key.busy = False
            if used:
                key.finished_at = time.monotonic()
            self._changed.notify_all()

    async def complete(self, messages: List[Dict[str, str]], temperature: float, key: Optional[ApiKey] = None) -> str:
        """Chat completion on `key` (already claimed) or the next available key, failing over on errors. Raises
        NoKeyAvailable when no request was sent at all, else the last request's error."""
        if self._closed:
            raise NoKeyAvailable("the API client is closed (the bot is shutting down)")
        tried: Set[str] = set()
        error: Exception = NoKeyAvailable("no API key available")
        while True:
            key = key or await self.acquire(tried)
            if key is None:
                raise error
            tried.add(key.name)
            try:
                return await self._request(key, messages, temperature)
            except Exception as exc:
                error, key = exc, None

    async def _request(self, key: ApiKey, messages: List[Dict[str, str]], temperature: float) -> str:
        """One call on the claimed `key`, which is always released. Failures are recorded on the key and re-raised."""
        payload, headers = self._request_body(key, messages, temperature)
        key.calls += 1
        try:
            data = await self._post(key, payload, headers)
            content = self._message_content(key, data)
        except Exception as exc:
            await self._record_failure(key, exc)
            raise
        finally:
            await self.release(key)
        key.strikes, key.alerted = 0, False
        return content

    @staticmethod
    def _request_body(
        key: ApiKey, messages: List[Dict[str, str]], temperature: float,
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        """The JSON payload and the headers of a chat-completion call on `key`."""
        payload: Dict[str, Any] = {"model": key.model, "temperature": temperature, "messages": messages}
        if cfg.ENABLE_REASONING:
            payload["reasoning"] = {"effort": cfg.REASONING_EFFORT, "exclude": True}
        headers = {"Content-Type": "application/json"}
        if key.api_key:
            headers["Authorization"] = f"Bearer {key.api_key}"
        return payload, headers

    async def _post(self, key: ApiKey, payload: Dict[str, Any], headers: Dict[str, str]) -> Any:
        """POST to the key's endpoint and return the decoded JSON body; any status but 200 raises APIError."""
        async with self._http().post(key.url, json=payload, headers=headers) as response:
            if response.status != 200:
                logger.warning("API key %s got HTTP %s: %s", key.name, response.status, (await response.text())[:300])
                raise APIError(f"HTTP {response.status}", response.status, _retry_after(response.headers))
            return await response.json(content_type=None)

    @staticmethod
    def _message_content(key: ApiKey, data: Any) -> str:
        """The reply text in an OpenAI-style response (None counts as empty); any other shape raises APIError."""
        try:
            return str(data["choices"][0]["message"]["content"] or "")
        except (KeyError, IndexError, TypeError):
            logger.warning("API key %s returned an unexpected response: %s", key.name, str(data)[:300])
            raise APIError("unexpected response shape") from None

    @staticmethod
    def _server_wait(exc: Exception) -> float:
        """The wait in seconds the server asked for, between 0 and MAX_RATE_LIMIT_COOLDOWN (nan counts as none)."""
        seconds = getattr(exc, "retry_after", None) or 0.0
        return min(max(0.0, seconds), MAX_RATE_LIMIT_COOLDOWN)  # max() turns nan into 0.0

    async def _record_failure(self, key: ApiKey, exc: Exception) -> None:
        """Cool the key down after a failure: 401/403 disables it, 429 backs off exponentially (alerting once at the
        cap), anything else waits ERROR_COOLDOWN."""
        key.failures += 1
        key.last_error = "timed out" if isinstance(exc, asyncio.TimeoutError) else str(exc)[:200]
        status = getattr(exc, "status", None)
        if status in (401, 403):
            key.disabled_reason = f"HTTP {status}"
            logger.error("API key %s was rejected (%s) and is now disabled", key.name, status)
            await self.on_alert(
                f"🔑 API key `{key.name}` was rejected (HTTP {status}) and has been disabled. "
                "Remove and re-add it with `/apikey`."
            )
            return
        if status == 429:
            key.strikes += 1
            backoff = min(RATE_LIMIT_COOLDOWN * 2 ** (key.strikes - 1), MAX_RATE_LIMIT_COOLDOWN)
            cooldown = max(self._server_wait(exc), backoff)
            if cooldown >= MAX_RATE_LIMIT_COOLDOWN and not key.alerted:
                key.alerted = True
                await self.on_alert(
                    f"🔑 API key `{key.name}` keeps getting rate-limited and has probably hit its limit. "
                    f"It's cooling down for {int(cooldown // 60)} min at a time."
                )
        else:
            cooldown = ERROR_COOLDOWN
        key.cooldown_until = time.monotonic() + cooldown
        logger.warning("API key %s failed (%s); cooling down for %ds", key.name, key.last_error, cooldown)

    async def _complete_translation(
        self, system_prompt: str, user_payload: Dict[str, Any], key: Optional[ApiKey] = None,
        on_sent: Optional[Callable[[], None]] = None, what: str = "",
    ) -> str:
        """A translation call: the system prompt, then the payload as JSON in the user message, at TRANSLATION_TEMPERATURE.
        Nothing is cut to fit (decisions.md P6): a user message over the budget is sent whole and logged (`what`
        names the request). `on_sent` is called once when the call reached the API (it succeeded, or a request was
        sent and failed)."""
        sent = on_sent or (lambda: None)
        user_message = json.dumps(user_payload, ensure_ascii=False)
        budget = _prompt_budget(system_prompt)
        if len(user_message) > budget:
            logger.warning("%s is %d characters, over the %d-character budget (MAX_CONTEXT_TOKENS); sending it whole.",
                           what or "A translation request", len(user_message), budget)
        try:
            content = await self.complete([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ], temperature=TRANSLATION_TEMPERATURE, key=key)
        except NoKeyAvailable:  # nothing was sent
            raise
        except Exception:  # a request went out and failed (a cancelled call is not counted)
            sent()
            raise
        sent()
        return content

    async def translate_batch(
        self, items: List[TranslationItem], target_language: str, glossary_terms: Optional[List[str]],
        key: Optional[ApiKey] = None, *, personality: str, max_context: int,
        on_sent: Optional[Callable[[], None]] = None,
    ) -> List[TranslationResult]:
        """One result per item, in order. Items already in the target language come back skipped. The items (one
        server) go as per-channel transcripts (batch_payload), with gap lines unless `max_context` (the server's
        MAX_CONTEXT_MESSAGES) is 0. `personality` is the server's note tone ("" for none). `on_sent` is called once
        if the call reached the API."""
        system_prompt = render_prompt(BATCH_PROMPT, target_language, glossary_terms, personality, max_context)
        payload, order = batch_payload(items, max_context)
        what = f"A batch of {len(items)} message(s)"
        try:
            content = await self._complete_translation(system_prompt, payload, key=key, on_sent=on_sent, what=what)
        except Exception as exc:
            _log_request_failure(exc)
            return [TranslationResult("", failed=True) for _ in items]
        by_id = _parse_batch(content, [items[index] for index in order], target_language)
        results: List[TranslationResult] = [TranslationResult("", failed=True) for _ in items]
        for number, index in enumerate(order):
            results[index] = by_id[number]
        return results

    async def translate_single(
        self, item: TranslationItem, target_language: str, glossary_terms: Optional[List[str]],
        query: str = "", *, personality: str, max_context: int, on_sent: Optional[Callable[[], None]] = None,
    ) -> TranslationResult:
        """Forced translation of one item (single_payload), optionally answering `query` about it. `personality` is
        the server's note tone ("" for none), `max_context` its MAX_CONTEXT_MESSAGES. `on_sent` is called once if
        the call reached the API."""
        system_prompt = render_prompt(SINGLE_PROMPT, target_language, glossary_terms, personality, max_context)
        user_payload = single_payload(item, _truncate(query, 500))
        try:
            content = await self._complete_translation(system_prompt, user_payload, on_sent=on_sent,
                                                       what="A single translation")
        except Exception as exc:
            _log_request_failure(exc)
            return TranslationResult("", failed=True)

        text = item.text
        if _is_whole_skip(content):
            return TranslationResult(text, skipped=True)
        data = _extract_json(content)
        if isinstance(data, list):
            data = next((entry for entry in data if isinstance(entry, dict)), None)
        if not isinstance(data, dict):
            logger.error("Could not parse single-translation JSON from model output: %s", content[:300])
            return TranslationResult("", failed=True)
        return _result_from_entry(data, text, target_language, forced=True)

    async def chat(self, prompt: str, system_prompt: str, history: List[Dict[str, str]]) -> ChatReply:
        """Plain-text chat completion for /ask, keeping as much recent history as fits. A failed request or an empty
        answer comes back `failed`, with the warning to show."""
        prompt = _truncate(prompt, MAX_INPUT_CHARS)
        budget = max(MIN_ASK_HISTORY_CHARS, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN - len(system_prompt) - len(prompt))
        kept = self._recent_turns(history, budget)
        try:
            content = await self.complete(
                [{"role": "system", "content": system_prompt}, *kept, {"role": "user", "content": prompt}],
                temperature=ASK_TEMPERATURE,
            )
        except asyncio.TimeoutError:
            logger.error("Ask API request timed out")
            return ChatReply("⚠️ Request timed out. Try again in a moment.", failed=True)
        except Exception as exc:
            _log_request_failure(exc)
            return ChatReply("⚠️ Request failed. The details are in the bot's log.", failed=True)
        content = content.strip()
        return ChatReply(content) if content else ChatReply("⚠️ Empty response from the model.", failed=True)

    @staticmethod
    def _recent_turns(history: List[Dict[str, str]], budget: int) -> List[Dict[str, str]]:
        """The longest run of most recent turns whose contents fit in `budget` characters, oldest first."""
        kept: List[Dict[str, str]] = []
        used = 0
        for turn in reversed(history):
            used += len(turn["content"])
            if used > budget:
                break
            kept.insert(0, turn)
        return kept
