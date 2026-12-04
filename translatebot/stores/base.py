"""JsonStore: the base class for the JSON-file stores."""

import json
import os
from typing import Any

from translatebot import config
from translatebot.config import logger


class JsonStore:
    """One JSON file under DATA_DIR. Subclasses set `filename` and implement load() and dump()."""
    filename = ""

    def __init__(self):
        self.path = config.DATA_DIR / self.filename
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
            self.load(raw)
        except Exception as exc:
            # A bad file must not keep the bot from starting: begin empty (the next save() overwrites the bad file).
            logger.error("Failed to load %s: %s", self.filename, exc)
            self.load({})

    def load(self, raw: Any) -> None:
        """Fill the store from the parsed file ({} when the file is missing or unreadable)."""
        raise NotImplementedError

    def dump(self) -> Any:
        """The JSON-serialisable form of the store, as written by save()."""
        raise NotImplementedError

    def save(self) -> bool:
        """Write the file; False (logged) on failure. Goes through a .tmp file that is swapped in, so a crash never leaves half a file."""
        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            temporary.write_text(json.dumps(self.dump(), indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
            return True
        except Exception as exc:
            logger.error("Failed to save %s: %s", self.filename, exc)
            return False
