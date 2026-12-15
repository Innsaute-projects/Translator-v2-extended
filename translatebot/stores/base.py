"""JsonStore: the base class for the JSON-file stores."""

import json
import os
import time
from contextlib import contextmanager
from typing import Any, Iterator, Set

from translatebot import config
from translatebot.config import logger


def _owner_only(path: str, flags: int) -> int:
    """An `open()` opener that creates the file mode 0600 and also sets 0600 on a file that already exists."""
    descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _checked(value: Any, *types: type) -> Any:
    """`value` unchanged when it is one of `types`, else TypeError. A bool only counts when `bool` is listed.

    The message names the types only, never the value, so a misplaced secret is not logged.
    """
    if (isinstance(value, bool) and bool not in types) or not isinstance(value, types):
        expected = " or ".join(kind.__name__ for kind in types)
        raise TypeError(f"expected {expected}, got {type(value).__name__}")
    return value


class JsonStore:
    """One JSON file under DATA_DIR. Subclasses set `filename` and implement load() and dump().

    `unsaved` is True while the last save() failed: the change lives in memory only until the bot restarts.
    """
    filename = ""

    def __init__(self):
        self.path = config.DATA_DIR / self.filename
        self.unsaved = False
        self._dropped = False  # set by load() when it left anything out; the file is then kept as a .bad copy
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig")) if self.path.exists() else {}
            self.load(raw)
        except Exception as exc:
            # A bad file must not keep the bot from starting: begin empty, and keep a copy before a save replaces it.
            logger.error("Failed to load %s: %s", self.filename, exc)
            self._dropped = True
            self.load({})
        if self._dropped:
            self._keep_bad_copy()

    def load(self, raw: Any) -> None:
        """Fill the store from the parsed file ({} when the file is missing or unreadable).

        Each entry is read inside `_skip_if_bad`, so one bad entry is logged and left out instead of failing the file.
        """
        raise NotImplementedError

    def dump(self) -> Any:
        """The JSON-serialisable form of the store, as written by save()."""
        raise NotImplementedError

    @contextmanager
    def _skip_if_bad(self, what: str) -> Iterator[None]:
        """Run the reading of one entry; if it raises, log it, leave the entry out and carry on with the next."""
        try:
            yield
        except Exception as exc:
            logger.error("Skipped a bad entry in %s (%s): %s", self.filename, what, exc)
            self._dropped = True

    def _id_set(self, values: Any, what: str) -> Set[int]:
        """A list of Discord IDs as a set of ints; an entry that isn't an ID is skipped."""
        ids: Set[int] = set()
        for value in _checked(values, list):
            with self._skip_if_bad(f"{what} {value!r}"):
                ids.add(int(value))
        return ids

    def _keep_bad_copy(self) -> None:
        """Copy the file as loaded to `<file>.<UTC YYYYmmdd-HHMMSS>.bad`, so what load() left out stays recoverable."""
        if not self.path.exists():
            return
        copy = self.path.with_name(f"{self.path.name}.{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.bad")
        try:
            with open(copy, "wb", opener=_owner_only) as handle:
                handle.write(self.path.read_bytes())
            logger.warning("Kept a copy of %s as %s.", self.filename, copy.name)
        except Exception as exc:
            logger.error("Failed to keep a copy of %s: %s", self.filename, exc)

    def save(self) -> bool:
        """Write the file; False (logged, and `unsaved` set) on failure.

        Creates the data directory if needed. The file is owner-only (0600) and goes through a .tmp file that is
        swapped in, so a crash never leaves half a file.
        """
        temporary = self.path.with_name(self.path.name + ".tmp")
        try:
            text = json.dumps(self.dump(), indent=2)
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with open(temporary, "w", encoding="utf-8", opener=_owner_only) as handle:
                handle.write(text)
            os.replace(temporary, self.path)
        except Exception as exc:
            logger.error("Failed to save %s: %s", self.filename, exc)
            self.unsaved = True
            return False
        self.unsaved = False
        return True
