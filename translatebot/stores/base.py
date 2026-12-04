"""JsonStore: the base class for the JSON-file stores."""

import json
import os
from typing import Any

from translatebot import config
from translatebot.config import logger


class JsonStore:
    filename = ""

    def __init__(self):
        self.path = config.DATA_DIR / self.filename
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
            self.load(raw)
        except Exception as exc:
            logger.error("Failed to load %s: %s", self.filename, exc)
            self.load({})

    def load(self, raw: Any) -> None:
        raise NotImplementedError

    def dump(self) -> Any:
        raise NotImplementedError

    def save(self) -> bool:
        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            temporary.write_text(json.dumps(self.dump(), indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
            return True
        except Exception as exc:
            logger.error("Failed to save %s: %s", self.filename, exc)
            return False
