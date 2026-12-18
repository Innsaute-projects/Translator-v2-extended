"""A local OpenAI-style model server for tests (task 4): scripted replies, every request recorded."""
from __future__ import annotations

import asyncio
import json
import socket
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, List, Optional, Union

from aiohttp import web


@dataclass
class Reply:
    """One scripted answer. `content` becomes choices[0].message.content; `body` replaces the whole body."""

    content: Optional[str] = None
    status: int = 200
    retry_after: Optional[Union[float, str]] = None
    body: Optional[str] = None
    delay: float = 0.0

    def render(self) -> web.Response:
        headers = {} if self.retry_after is None else {"Retry-After": str(self.retry_after)}
        if self.body is not None:
            text = self.body
        elif self.status == 200:
            text = json.dumps({"choices": [{"message": {"role": "assistant", "content": self.content or ""}}]})
        else:
            text = json.dumps({"error": {"message": self.content or f"fake HTTP {self.status}"}})
        return web.Response(status=self.status, text=text, content_type="application/json", headers=headers)


@dataclass
class Request:
    """One request the bot made. `payload` is the last message's content parsed as JSON (None if it isn't JSON)."""

    path: str
    headers: Dict[str, str]
    body: Any

    @property
    def api_key(self) -> str:
        return self.headers.get("Authorization", "").removeprefix("Bearer ")

    @property
    def messages(self) -> List[Dict[str, str]]:
        return self.body.get("messages", []) if isinstance(self.body, dict) else []

    @property
    def system(self) -> str:
        return next((m["content"] for m in self.messages if m.get("role") == "system"), "")

    @property
    def user(self) -> str:
        return self.messages[-1]["content"] if self.messages else ""

    @property
    def payload(self) -> Any:
        try:
            return json.loads(self.user)
        except ValueError:
            return None

    @property
    def transcripts(self) -> List[List[Dict[str, Any]]]:
        """Each channel's transcript in a batch request ({"channels": [...]}), or the one transcript of a single
        request ({"transcript": [...]}); [] for anything else."""
        payload = self.payload
        if not isinstance(payload, dict):
            return []
        if isinstance(payload.get("channels"), list):
            return [channel.get("transcript", []) for channel in payload["channels"]]
        if isinstance(payload.get("transcript"), list):
            return [payload["transcript"]]
        return []

    @property
    def items(self) -> List[Dict[str, Any]]:
        """The entries with an "id" (the messages to translate) of a batch or single request, in transcript order."""
        return [entry for transcript in self.transcripts for entry in transcript
                if isinstance(entry, dict) and "id" in entry]


Handler = Callable[[Request], Union[Reply, str, dict, list, None]]


@dataclass
class FakeModel:
    """aiohttp server on 127.0.0.1 (random port). Replies come from the script queue, then `handler`.

    A request with nothing scripted and no handler gets HTTP 500 and is listed in `unexpected`; the fixture
    fails the test for it unless `strict` is False.
    """

    requests: List[Request] = field(default_factory=list)
    handler: Optional[Handler] = None
    strict: bool = True
    unexpected: List[Request] = field(default_factory=list)
    _script: Deque[Reply] = field(default_factory=deque)
    _runner: Optional[web.AppRunner] = None
    port: int = 0
    in_flight: int = 0  # requests being answered right now (settle() waits for them)

    @property
    def url(self) -> str:
        """The base URL, as a user would give it to /apikey add."""
        return f"http://127.0.0.1:{self.port}/v1"

    @property
    def endpoint(self) -> str:
        return f"{self.url}/chat/completions"

    def reply(self, content: Optional[str] = None, *, status: int = 200, retry_after: Any = None,
              body: Optional[str] = None, delay: float = 0.0, times: int = 1) -> "FakeModel":
        """Queue a reply `times` times: reply("text"), reply(status=429, retry_after=5), reply(body="not json")."""
        for _ in range(times):
            self._script.append(Reply(content, status, retry_after, body, delay))
        return self

    def reply_json(self, data: Any, **kwargs: Any) -> "FakeModel":
        return self.reply(json.dumps(data, ensure_ascii=False), **kwargs)

    def translations(self, *texts: str, source: str = "de", **kwargs: Any) -> "FakeModel":
        """Queue one batch answer: item i is translated to texts[i]."""
        entries = [{"id": i, "translation": t, "source_language": source} for i, t in enumerate(texts)]
        return self.reply_json({"translations": entries}, **kwargs)

    @property
    def pending(self) -> int:
        """Scripted replies not used yet."""
        return len(self._script)

    def attach(self, bot: Any, *, interval: Optional[float] = None) -> Any:
        """Point every key of bot.keys at this server (in memory only); optionally set every key's interval."""
        for key in bot.keys.keys:
            key.url = self.endpoint
            if interval is not None:
                key.interval = interval
        return bot

    async def start(self) -> "FakeModel":
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", self._handle)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        await web.SockSite(self._runner, sock).start()
        return self

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    async def _handle(self, http_request: web.Request) -> web.Response:
        self.in_flight += 1
        try:
            return await self._answer(http_request)
        finally:
            self.in_flight -= 1

    async def _answer(self, http_request: web.Request) -> web.Response:
        raw = await http_request.text()
        try:
            body: Any = json.loads(raw)
        except ValueError:
            body = raw
        request = Request(http_request.path, dict(http_request.headers), body)
        self.requests.append(request)
        if http_request.method != "POST" or not http_request.path.endswith("/chat/completions"):
            return web.Response(status=404, text="fake model: unknown route")
        reply = self._script.popleft() if self._script else self._from_handler(request)
        if reply is None:
            self.unexpected.append(request)
            reply = Reply("fake model: no scripted reply", status=500)
        if reply.delay:
            await asyncio.sleep(reply.delay)
        return reply.render()

    def _from_handler(self, request: Request) -> Optional[Reply]:
        if self.handler is None:
            return None
        answer = self.handler(request)
        if answer is None or isinstance(answer, Reply):
            return answer
        if isinstance(answer, str):
            return Reply(answer)
        return Reply(json.dumps(answer, ensure_ascii=False))


def echo_translator(prefix: str = "EN: ", source: str = "de") -> Handler:
    """A handler that 'translates' every batch or single request to prefix + original text."""

    def handle(request: Request) -> Any:
        payload = request.payload
        if isinstance(payload, dict) and isinstance(payload.get("channels"), list):
            return {"translations": [{"id": item["id"], "translation": prefix + item["text"], "source_language": source}
                                     for item in request.items]}
        if isinstance(payload, dict) and isinstance(payload.get("transcript"), list) and request.items:
            return {"translation": prefix + request.items[0]["text"], "source_language": source}
        if isinstance(payload, dict) and isinstance(payload.get("messages"), list):
            return {"translations": [{"id": item["id"], "translation": prefix + item["text"], "source_language": source}
                                     for item in payload["messages"]]}
        if isinstance(payload, dict) and "text" in payload:
            return {"translation": prefix + payload["text"], "source_language": source}
        return Reply(f"{prefix}{request.user}")

    return handle
