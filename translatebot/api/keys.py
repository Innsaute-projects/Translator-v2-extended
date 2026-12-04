"""API key store: the ApiKey record, endpoint normalization and the persisted key list."""

import time
from dataclasses import dataclass
from typing import Any, List, Optional

from translatebot.stores.base import JsonStore
from translatebot.api.parsing import DEFAULT_KEY_INTERVAL


# Only these are saved; the rest of ApiKey (busy, cooldown, strikes, ...) is runtime state that starts fresh at launch.
_PERSISTED_KEY_FIELDS = ("name", "url", "api_key", "model", "interval")


@dataclass
class ApiKey:
    name: str
    url: str
    api_key: str
    model: str
    interval: float = DEFAULT_KEY_INTERVAL
    busy: bool = False
    finished_at: float = float("-inf")
    cooldown_until: float = 0.0
    strikes: int = 0
    disabled_reason: str = ""
    alerted: bool = False
    calls: int = 0
    failures: int = 0
    last_error: str = ""

    def ready_at(self) -> float:
        """The time.monotonic() moment the key may be used again: its interval after the last call, or the end of a cooldown."""
        return max(self.finished_at + self.interval, self.cooldown_until)

    def status(self) -> str:
        """A short phrase for /apikey list."""
        if self.disabled_reason:
            return f"disabled ({self.disabled_reason})"
        if self.busy:
            return "busy"
        wait = self.cooldown_until - time.monotonic()
        return f"cooling down ({int(wait)}s)" if wait > 0 else "ready"


def normalize_endpoint(url: str) -> str:
    """The chat-completions URL for a base URL, whether or not the user typed the path."""
    base = url.strip().rstrip("/")
    return base if base.endswith("/chat/completions") else f"{base}/chat/completions"


class ApiKeyStore(JsonStore):
    """The model API keys the owner added with /apikey, in the order they were added."""
    filename = "api_keys.json"

    def load(self, raw: Any) -> None:
        self.keys: List[ApiKey] = [
            ApiKey(**{name: entry[name] for name in _PERSISTED_KEY_FIELDS if name in entry})
            for entry in raw.get("keys", [])
        ]

    def dump(self) -> Any:
        return {"keys": [{name: getattr(key, name) for name in _PERSISTED_KEY_FIELDS} for key in self.keys]}

    def get(self, name: str) -> Optional[ApiKey]:
        """The key called `name`, or None."""
        return next((key for key in self.keys if key.name == name), None)

    def next_name(self) -> str:
        """The first free name of the form key1, key2, ..."""
        number = 1
        while self.get(f"key{number}"):
            number += 1
        return f"key{number}"

    def add(self, key: ApiKey) -> None:
        """Append and save; the caller checks that the name is free."""
        self.keys.append(key)
        self.save()

    def remove(self, name: str) -> bool:
        """False if there is no key with that name."""
        key = self.get(name)
        if key is None:
            return False
        self.keys.remove(key)
        self.save()
        return True
