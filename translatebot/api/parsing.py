"""API response parsing: translation items, output budgets, APIError and batch-response parsing."""

import asyncio
import json
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from translatebot.config import logger, CHARS_PER_TOKEN, MAX_LANGUAGE_LABEL, same_language, cfg
from translatebot.text import _truncate
from translatebot.prompts import SKIP_SENTINEL, BATCH_PROMPT, render_prompt
from translatebot.cache import TranslationResult


ITEM_OVERHEAD_CHARS = 40
DEFAULT_KEY_INTERVAL = 5.0
ERROR_COOLDOWN = 30.0
RATE_LIMIT_COOLDOWN = 60.0
MAX_RATE_LIMIT_COOLDOWN = 600.0
MAX_COOLDOWN_WAIT = 30.0


@dataclass
class TranslationItem:
    text: str
    context: str = ""

    @property
    def size(self) -> int:
        return len(self.text) + len(self.context) + ITEM_OVERHEAD_CHARS


def _prompt_budget(system_prompt: str) -> int:
    return max(200, cfg.MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN - len(system_prompt))


def batch_budget(target_language: str, glossary_terms: Optional[List[str]]) -> int:
    return _prompt_budget(render_prompt(BATCH_PROMPT, target_language, glossary_terms))


def fit_to_budget(items: Sequence[TranslationItem], budget: int) -> List[Tuple[str, str]]:
    """(text, context) per item, shrunk proportionally (context first) only if the total exceeds `budget`."""
    total = sum(item.size for item in items)
    if total <= budget:
        return [(item.text, item.context) for item in items]
    fitted = []
    for item in items:
        share = int(budget * item.size / total)
        text = _truncate(item.text, max(share - len(item.context), int(share * 0.7)))
        fitted.append((text, _truncate(item.context, max(0, share - len(text)))))
    return fitted


class APIError(Exception):
    def __init__(self, message: str, status: Optional[int] = None, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def _retry_after(headers: Any) -> Optional[float]:
    try:
        return max(0.0, float(headers.get("Retry-After", "")))
    except ValueError:
        return None


def _is_skip(value: str) -> bool:
    """True for 'SKIP', 'skip.', '"SKIP"', '`SKIP`', etc."""
    return bool(value) and value.strip(" \t\r\n.!\"'`*").upper() == SKIP_SENTINEL


def _extract_json(content: str) -> Any:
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
    decoder = json.JSONDecoder()
    for start, character in enumerate(cleaned):
        if character in "{[":
            try:
                return decoder.raw_decode(cleaned, start)[0]
            except ValueError:
                continue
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
    translation = str(entry.get("translation") or "").strip()
    result = TranslationResult(
        translation=translation,
        source_language=str(entry.get("source_language") or "").strip()[:MAX_LANGUAGE_LABEL] or "unknown",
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


def _parse_batch(content: str, items: Sequence[TranslationItem], target_language: str) -> List[TranslationResult]:
    if _is_whole_skip(content):
        return [TranslationResult(item.text, skipped=True) for item in items]

    entries = _extract_entries(content)
    if entries is None:
        logger.error("Could not parse translation JSON from model output: %s", content[:300])
        return [TranslationResult("", failed=True) for _ in items]

    if len(items) == 1 and len(entries) == 1:
        by_id = {0: entries[0]}
    else:
        by_id = {}
        for entry in entries:
            try:
                by_id[int(entry["id"])] = entry
            except (KeyError, TypeError, ValueError):
                continue

    results = []
    for index, item in enumerate(items):
        entry = by_id.get(index)
        if entry is None:
            logger.warning("Model returned no entry for item %d; treating it as skipped.", index)
            results.append(TranslationResult(item.text, skipped=True))
        else:
            results.append(_result_from_entry(entry, item.text, target_language))
    return results


def _log_request_failure(exc: Exception) -> None:
    if isinstance(exc, asyncio.TimeoutError):
        logger.error("API request timed out on every available key")
    elif isinstance(exc, APIError):
        logger.error("API request failed on every available key: %s", exc)
    else:
        logger.exception("API request failed: %s", exc)
