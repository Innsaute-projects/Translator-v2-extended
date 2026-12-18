"""API response parsing: translation items, output budgets, APIError and batch-response parsing."""

import json
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from translatebot.config import (
    logger, CHARS_PER_TOKEN, ITEM_OVERHEAD_CHARS, MAX_RATE_LIMIT_COOLDOWN, normalize_language, same_language, cfg,
)
from translatebot.text import _truncate
from translatebot.prompts import SKIP_SENTINEL, BATCH_PROMPT, render_prompt
from translatebot.cache import TranslationResult


@dataclass
class TranslationItem:
    """One message to translate with the earlier conversation that explains it."""
    text: str
    context: str = ""

    @property
    def size(self) -> int:
        """Characters this item adds to the request."""
        return len(self.text) + len(self.context) + ITEM_OVERHEAD_CHARS


def _prompt_budget(system_prompt: str) -> int:
    """Characters left for the user message once the system prompt is counted (never below 200)."""
    return max(200, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN - len(system_prompt))


def batch_budget(target_language: str, glossary_terms: Optional[List[str]], personality: str) -> int:
    """The character budget for the items of one batch request (`personality`: the server's note tone, or "")."""
    return _prompt_budget(render_prompt(BATCH_PROMPT, target_language, glossary_terms, personality))


def fit_to_budget(items: Sequence[TranslationItem], budget: int) -> List[Tuple[str, str]]:
    """(text, context) per item, shrunk proportionally (context first) only if the total exceeds `budget`."""
    total = sum(item.size for item in items)
    if total <= budget:
        return [(item.text, item.context) for item in items]
    fitted = []
    for item in items:
        share = int(budget * item.size / total)
        # Each item gets a share of the budget by its size. The text keeps at least 70% of that share, so the
        # context is what shrinks first.
        text = _truncate(item.text, max(share - len(item.context), int(share * 0.7)))
        fitted.append((text, _truncate(item.context, max(0, share - len(text)))))
    return fitted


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


def _result_from_entry(entry: dict, original: str, target_language: str) -> TranslationResult:
    """One parsed entry as a result, its source language normalised to one code. It counts as skipped (the original
    text, no note) when the model said SKIP, repeated the original, or reported the target language as the source;
    an empty translation is a failure."""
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
        or same_language(result.source_language, target_language)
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
            results.append(_result_from_entry(entry, item.text, target_language))
    return results

