"""Translation items and the request payloads built from them, budgets, APIError and batch-response parsing."""

import json
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from translatebot.config import (
    logger, CHARS_PER_TOKEN, ITEM_OVERHEAD_CHARS, MAX_RATE_LIMIT_COOLDOWN, normalize_language, same_language, cfg,
)
from translatebot.prompts import SKIP_SENTINEL, BATCH_PROMPT, render_prompt
from translatebot.cache import TranslationResult
from translatebot.context import ContextMessage, earlier_limit


@dataclass
class TranslationItem:
    """One message to translate and what the model sees around it.

    `author` is its author_name ("" for text a user typed), `reply_to` the quote of the message it replies to ("" if
    none), `context` the messages just before it in its channel, oldest first and with no gap between them or before
    the message itself. `message_id` and `channel_id` place it in its channel's transcript (0 when it has no message);
    `channel` and `server` are the names sent with it. `earlier_ids` are the ids of up to context.earlier_limit
    messages just before its context, taken with it to count a gap before it (None when not known). `requested` marks
    a batch item someone asked for: the model may not skip it unless it is already in the target language."""
    text: str
    author: str = ""
    reply_to: str = ""
    context: Sequence[ContextMessage] = ()
    message_id: int = 0
    channel_id: int = 0
    channel: str = ""
    server: str = ""
    earlier_ids: Optional[Tuple[int, ...]] = None
    requested: bool = False

    def entry(self, number: int) -> Dict[str, Any]:
        """Its transcript entry with "id" `number`."""
        entry: Dict[str, Any] = {"id": number}
        if self.author:
            entry["author"] = self.author
        entry["text"] = self.text
        if self.reply_to:
            entry["reply_to"] = self.reply_to
        if self.requested:
            entry["requested"] = True
        return entry

    @cached_property
    def size(self) -> int:
        """Characters this item adds to a batch request at most: the request it would make alone, its full context
        and quote included (ITEM_OVERHEAD_CHARS covers its id and a gap marker)."""
        alone = {"server": self.server, "channels": [
            {"name": self.channel, "transcript": [c.entry() for c in self.context] + [self.entry(0)]}]}
        return len(json.dumps(alone, ensure_ascii=False)) + ITEM_OVERHEAD_CHARS


def _prompt_budget(system_prompt: str) -> int:
    """Characters left for the user message once the system prompt is counted (never below 200)."""
    return max(200, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN - len(system_prompt))


def batch_budget(target_language: str, glossary_terms: Optional[List[str]], personality: str, max_context: int) -> int:
    """The character budget for the items of one batch request (`personality`: the server's note tone, or "";
    `max_context`: its MAX_CONTEXT_MESSAGES)."""
    return _prompt_budget(render_prompt(BATCH_PROMPT, target_language, glossary_terms, personality, max_context))


Row = Tuple[int, int, int]
"""A transcript row: (message id, 0, copy) for a message (copy > 0 for the same message queued again), or
(id of the last context message, 1, item index) for an item with no message."""


def _message_row(row: Row) -> Row:
    """The row of the message itself: the copies of one message (the same message queued twice) count as one."""
    return (row[0], 0, 0) if row[1] == 0 else row


def _neighbours(previous: Row, key: Row, links: Set[Tuple[Row, Row]]) -> bool:
    """True when two consecutive rows are copies of one message, or an item's context shows they are next to each
    other in their channel (`links` holds message rows, see _message_row)."""
    return _message_row(previous) == _message_row(key) or (_message_row(previous), _message_row(key)) in links


def _channel_rows(items: Sequence[TranslationItem]) -> Dict[int, Dict[str, Any]]:
    """Per channel id, in the order the items name them: its name, its rows (row -> item index or ContextMessage:
    every item and every message of their contexts once, an item replacing its own message's context row), the
    pairs of rows an item's context shows to be neighbours, and the earlier_ids known before each item's first row."""
    channels: Dict[int, Dict[str, Any]] = {}
    for index, item in enumerate(items):
        channel = channels.setdefault(item.channel_id, {"name": item.channel, "rows": {}, "links": set(), "earlier": {}})
        run = [(message.message_id, 0, 0) for message in item.context]
        for key, message in zip(run, item.context):
            channel["rows"].setdefault(key, message)
        if item.message_id:
            # Its message's row (replacing a context row); the same message queued twice gets a row per item.
            copy = 0
            while isinstance(channel["rows"].get((item.message_id, 0, copy)), int):
                copy += 1
            own = (item.message_id, 0, copy)
        else:  # an item with no message (typed text, tests) goes right after its own context
            own = (run[-1][0] if run else 0, 1, index)
        channel["rows"][own] = index
        run.append(own)
        channel["links"].update((_message_row(a), _message_row(b)) for a, b in zip(run, run[1:]))
        if item.earlier_ids is not None:
            channel["earlier"][_message_row(run[0])] = item.earlier_ids
    return channels


def _gap_count(previous: Row, key: Row, earlier: Dict[Row, Tuple[int, ...]], limit: int) -> Optional[int]:
    """How many messages lie between two consecutive rows: the earlier_ids taken before `key` (an item's first row)
    that are newer than `previous`; `limit` (earlier_limit) or more means at least that many. None when not known:
    no ids were taken, or they don't reach back to `previous` although the fetch took fewer than `limit`."""
    ids = earlier.get(_message_row(key))
    if ids is None or previous[1] != 0:
        return None
    newer = sum(1 for message_id in ids if message_id > previous[0])
    if newer == len(ids) < limit:
        return None
    return newer


def gap_line(count: Optional[int], limit: int) -> str:
    """The transcript line for `count` messages left out (decisions.md P8): "... 3 more messages ...", "... 1 more
    message ...", "... 50+ more messages ..." at `limit` (earlier_limit), "... more messages ..." when not known."""
    if count is None:
        return "... more messages ..."
    if count >= limit:
        return f"... {limit}+ more messages ..."
    return f"... {count} more {'message' if count == 1 else 'messages'} ..."


def batch_payload(items: Sequence[TranslationItem], max_context: int) -> Tuple[Dict[str, Any], List[int]]:
    """The batch user message for `items` (one server) and the item index of each "id" in turn.

    One channel object per channel, in the order the items name them; each transcript holds every item and every
    message of their contexts once, in time order (_channel_rows). Ids count up in transcript order. Unless
    `max_context` (the server's MAX_CONTEXT_MESSAGES) is 0, a gap_line sits between two consecutive entries that no
    item's context shows to be neighbours, counted from the items' earlier_ids (no line for a count of 0). Nothing
    here calls Discord: the counts come with the items."""
    limit = earlier_limit(max_context)
    order: List[int] = []
    payload_channels = []
    for channel in _channel_rows(items).values():
        transcript: List[Any] = []
        previous = None
        for key in sorted(channel["rows"]):
            if max_context > 0 and previous is not None and not _neighbours(previous, key, channel["links"]):
                count = _gap_count(previous, key, channel["earlier"], limit)
                if count != 0:
                    transcript.append(gap_line(count, limit))
            row = channel["rows"][key]
            if isinstance(row, int):
                transcript.append(items[row].entry(len(order)))
                order.append(row)
            else:
                transcript.append(row.entry())
            previous = key
        payload_channels.append({"name": channel["name"], "transcript": transcript})
    server = items[0].server if items else ""
    return {"server": server, "channels": payload_channels}, order


def single_payload(item: TranslationItem, query: str) -> Dict[str, Any]:
    """The single-translation user message: the item as "id" 0 after its context, and the user's `query`."""
    return {
        "server": item.server, "channel": item.channel,
        "transcript": [message.entry() for message in item.context] + [item.entry(0)],
        "query": query,
    }


class APIError(Exception):
    """A failed model call. `status` is the HTTP status, if any; `retry_after` is the server's wait in seconds."""
    def __init__(self, message: str, status: Optional[int] = None, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def _retry_after(headers: Any) -> Optional[float]:
    """Seconds from a Retry-After header, between 0 and MAX_RATE_LIMIT_COOLDOWN (a huge or infinite value counts as
    the cap); None when it is absent or not a number."""
    try:
        seconds = float(headers.get("Retry-After", ""))
    except ValueError:
        return None
    return min(max(0.0, seconds), MAX_RATE_LIMIT_COOLDOWN)  # max() turns nan into 0.0


def _is_skip(value: str) -> bool:
    """True only for the exact marker 'SKIP' (capitals, nothing else once the whitespace around it is trimmed)."""
    return value.strip() == SKIP_SENTINEL


# `_extract_json` gives up once its failed tries have scanned this many times the length of the reply in total.
_MAX_SCAN_PASSES = 4


def _extract_json(content: str) -> Any:
    """The first JSON value in a model reply, tolerating a code fence or chatter around it; None if there is none."""
    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.strip("`").splitlines()
        if lines and not lines[0].lstrip().startswith(("{", "[")):
            lines = lines[1:]
        cleaned = "\n".join(lines).strip()
    try:
        return json.loads(cleaned)
    except ValueError:
        pass
    except RecursionError:  # nested too deeply to be an answer
        return None
    decoder = json.JSONDecoder()
    scanned, scan_limit = 0, _MAX_SCAN_PASSES * len(cleaned)
    for start, character in enumerate(cleaned):
        if character in "{[":
            try:
                return decoder.raw_decode(cleaned, start)[0]
            except json.JSONDecodeError as error:
                scanned += max(1, error.pos - start)  # a failed try may scan to the end: bound the total work
                if scanned > scan_limit:
                    return None
            except ValueError:
                continue
            except RecursionError:
                return None
    return None


def _extract_entries(content: str) -> Optional[List[dict]]:
    """Translation entries from any reasonable shape the model answers in, or None if unparseable."""
    data = _extract_json(content)
    if isinstance(data, dict):
        data = data.get("translations", data)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return None
    return [entry for entry in data if isinstance(entry, dict)]


def _result_from_entry(entry: dict, original: str, target_language: str, forced: bool = False) -> TranslationResult:
    """One parsed entry as a result, its source language normalised to one code. It counts as skipped (the original
    text, no note) when the model said SKIP, repeated the original, or reported the target language as the source;
    an empty translation is a failure. In a `forced` translation (someone asked for it) the reported source language
    never discards a translation that differs from the original: mixed messages are often labelled as the target."""
    translation = str(entry.get("translation") or "").strip()
    result = TranslationResult(
        translation=translation,
        source_language=normalize_language(str(entry.get("source_language") or "")),
        note=str(entry.get("note") or "").strip(),
        answer=str(entry.get("answer") or "").strip(),
    )
    already_target = (
        _is_skip(translation)
        or translation == original.strip()
        or (same_language(result.source_language, target_language) and not (forced and translation))
    )
    if already_target:
        result.translation, result.note, result.skipped = original, "", True
    elif not translation:
        result.failed = True
    return result


def _is_whole_skip(content: str) -> bool:
    """The model skipped everything: bare 'SKIP', a JSON string "SKIP", or {"translations": "SKIP"}."""
    if _is_skip(content):
        return True
    data = _extract_json(content)
    if isinstance(data, dict):
        data = data.get("translations")
    return isinstance(data, str) and _is_skip(data)


def _entries_by_id(entries: Sequence[dict], single: bool, item_count: int) -> dict:
    """Entries keyed by their integer "id" (entries without a usable id are dropped; a repeated id keeps the
    last). With a lone item and a lone entry the id is not trusted: the entry belongs to item 0. Ids that are
    exactly 1..`item_count` are the model counting from 1: they are read as 0..`item_count` - 1."""
    if single:
        return {0: entries[0]}
    by_id = {}
    for entry in entries:
        try:
            by_id[int(entry["id"])] = entry
        except (KeyError, TypeError, ValueError):
            continue
    if set(by_id) == set(range(1, item_count + 1)):
        by_id = {number - 1: entry for number, entry in by_id.items()}
    return by_id


def _parse_batch(content: str, items: Sequence[TranslationItem], target_language: str) -> List[TranslationResult]:
    """One result per item, in order. An unparseable reply fails every item; so does an item the model gave no
    entry for (an entry cannot be matched to an item except by its id)."""
    if _is_whole_skip(content):
        return [TranslationResult(item.text, skipped=True) for item in items]

    entries = _extract_entries(content)
    if entries is None:
        logger.error("Could not parse translation JSON from model output: %s", content[:300])
        return [TranslationResult("", failed=True) for _ in items]

    by_id = _entries_by_id(entries, single=len(items) == 1 and len(entries) == 1, item_count=len(items))
    results = []
    for index, item in enumerate(items):
        entry = by_id.get(index)
        if entry is None:
            logger.warning("Model returned no entry for item %d; treating it as failed.", index)
            results.append(TranslationResult("", failed=True))
        else:
            results.append(_result_from_entry(entry, item.text, target_language, forced=item.requested))
    return results

