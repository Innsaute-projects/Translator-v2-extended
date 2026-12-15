"""JsonStore: the base class for the JSON-file stores."""

import glob
import json
import os
import re
import stat
import time
from contextlib import contextmanager
from typing import Any, Iterator, Optional, Set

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


def _snowflake(value: Any) -> int:
    """A Discord ID from the file: an int (not a bool) or a string of digits; anything else raises."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        return int(value)
    return _checked(value, int)


class JsonStore:
    """One JSON file under DATA_DIR. Subclasses set `filename` and implement load() and dump().

    `unsaved` is True while the last save() failed: the change lives in memory only until the bot restarts.
    When load() left anything out, the file as loaded is copied to a .bad file first; until that copy exists,
    save() refuses to write over the file.
    """
    filename = ""

    def __init__(self):
        self.path = config.DATA_DIR / self.filename
        self.unsaved = False
        self._dropped = False  # set by load() when it left anything out
        self._copy_pending = False  # the file still needs its .bad copy; save() won't replace it until it has one
        self._copy_failure_logged = False
        self._loaded_bytes: Optional[bytes] = None
        if self.path.exists():
            self._restrict_mode()
        try:
            if self.path.exists():
                self._loaded_bytes = self.path.read_bytes()
                raw = _checked(json.loads(self._loaded_bytes.decode("utf-8-sig")), dict)  # every data file is an object
            else:
                raw = {}
            self.load(raw)
        except Exception as exc:
            # A bad file must not keep the bot from starting: begin empty, and keep a copy before a save replaces it.
            logger.error("Failed to load %s: %s", self.filename, exc)
            self._dropped = True
            self.load({})
        if self._dropped:
            self._copy_pending = True
            self._try_keep_bad_copy()
        else:
            self._loaded_bytes = None

    def load(self, raw: Any) -> None:
        """Fill the store from the parsed file ({} when the file is missing or unreadable).

        Each entry (the smallest piece with its own meaning: one ID, one setting, one term, one counter) is read
        inside `_skip_if_bad` or `_field`, so a bad one is logged and left out without taking its neighbours along.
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

    def _field(self, raw: dict, key: str, default: Any, *types: type, what: str = "") -> Any:
        """`raw[key]` when it is one of `types`; the default when it is missing, or (logged) when it is bad."""
        if key in raw:
            with self._skip_if_bad(what or key):
                return _checked(raw[key], *types)
        return default

    def _id_set(self, raw: dict, key: str) -> Set[int]:
        """The list of Discord IDs at `raw[key]` as a set; each bad ID is skipped, and a non-list gives no IDs."""
        ids: Set[int] = set()
        for value in self._field(raw, key, [], list):
            with self._skip_if_bad(f"{key} {value!r}"):
                ids.add(_snowflake(value))
        return ids

    def _restrict_mode(self) -> None:
        """Make an existing file owner-only (0600) when group or others may access it (decision W8)."""
        if os.name != "posix":  # elsewhere the mode bits do not describe who may read the file
            return
        try:
            if stat.S_IMODE(self.path.stat().st_mode) & 0o077:
                self.path.chmod(0o600)
                logger.warning("Made %s readable by its owner only.", self.filename)
        except OSError as exc:
            logger.error("Failed to make %s owner-only: %s", self.filename, exc)

    def _try_keep_bad_copy(self) -> bool:
        """Make the pending .bad copy. True once it exists; a failure is logged once per store."""
        try:
            self._keep_bad_copy()
        except Exception as exc:
            if not self._copy_failure_logged:
                logger.error("Failed to keep a copy of %s, so it is not saved over until one is made: %s",
                             self.filename, exc)
                self._copy_failure_logged = True
            return False
        self._copy_pending = False
        self._loaded_bytes = None
        return True

    def _keep_bad_copy(self) -> None:
        """Copy the file as loaded to `<file>.<UTC YYYYmmdd-HHMMSS>.bad`, unless a copy with the same bytes exists."""
        content = self._loaded_bytes
        if content is None:
            if not self.path.exists():
                return  # nothing on disk to protect
            content = self.path.read_bytes()  # it could not be read at load: try again
        for existing in glob.glob(glob.escape(str(self.path)) + ".*.bad"):
            try:
                with open(existing, "rb") as handle:
                    if handle.read() == content:
                        return
            except OSError:
                continue
        copy = self.path.with_name(f"{self.path.name}.{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.bad")
        with open(copy, "wb", opener=_owner_only) as handle:
            handle.write(content)
        logger.warning("Kept a copy of %s as %s.", self.filename, copy.name)

    def save(self) -> bool:
        """Write the file; False (logged, and `unsaved` set) on failure.

        Creates the data directory if needed. The file is owner-only (0600) and goes through a .tmp file that is
        swapped in, so a crash never leaves half a file. Nothing is written while the file's .bad copy is pending.
        """
        if self._copy_pending and not self._try_keep_bad_copy():
            self.unsaved = True
            return False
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
