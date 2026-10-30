"""Gate 1: quality checks on a candidate memory item (PRD G1).

A candidate is well formed when it is a valid ``MemoryItem`` (checked by the model itself). This
gate adds four checks, and all of them always run so the log shows every failure at once.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from huntloop.config import GatesConfig
from huntloop.memory.models import MemoryItem

_WORD = re.compile(r"\w+")
_SQL_TOKEN = re.compile(r"\w+|[^\w\s]")

_IPV4 = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b",
)
_GUID = re.compile(r"\b[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\b")
_TIMESTAMP = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?",
)
_PATTERNS = (("IPv4 address", _IPV4), ("GUID", _GUID), ("timestamp", _TIMESTAMP))


class Gate1Result(BaseModel):
    """Outcome of Gate 1."""

    passed: bool
    checks: dict[str, bool]
    reasons: list[str]


def _words(text: str) -> set[str]:
    """Lowercase word tokens of a text."""
    return set(_WORD.findall(text.lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    """Jaccard similarity; 0 when both sets are empty."""
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    """All runs of ``n`` consecutive lowercase tokens in a text."""
    tokens = _SQL_TOKEN.findall(text.lower())
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def check_quality(
    candidate: MemoryItem,
    existing: Sequence[MemoryItem],
    *,
    forbidden_literals: Iterable[str],
    gold_sqls: Iterable[str],
    config: GatesConfig,
) -> Gate1Result:
    """Run the four Gate 1 checks.

    Checks:
        ``size``: description plus content is within ``max_item_chars``.
        ``not_duplicate``: word-set Jaccard similarity of title plus content against every
            existing item (other than an earlier version of the candidate itself) is below
            ``near_duplicate_jaccard``.
        ``no_literals``: none of ``forbidden_literals`` (case-insensitive) appears, and no IPv4
            address, GUID or ISO-like timestamp does.
        ``no_gold_leak``: the candidate shares no run of ``gold_sql_ngram`` consecutive tokens
            with any gold SQL.

    Args:
        candidate: The proposed item.
        existing: Items already in the store.
        forbidden_literals: Task-specific values such as hostnames, usernames or IPs.
        gold_sqls: Gold SQL of the learning tasks.
        config: Gate thresholds.

    Returns:
        Whether the candidate passed, each check's result and a reason for every failure.
    """
    reasons: list[str] = []
    text = f"{candidate.title}\n{candidate.description}\n{candidate.content}"

    size = len(candidate.description) + len(candidate.content)
    size_ok = size <= config.max_item_chars
    if not size_ok:
        reasons.append(f"size: {size} chars exceeds the limit of {config.max_item_chars}")

    candidate_words = _words(f"{candidate.title} {candidate.content}")
    similar = [
        other.id
        for other in existing
        if other.id != candidate.id
        and _jaccard(candidate_words, _words(f"{other.title} {other.content}"))
        >= config.near_duplicate_jaccard
    ]
    if similar:
        reasons.append(f"not_duplicate: near-duplicate of {', '.join(similar)}")

    found: list[str] = []
    lowered = text.lower()
    found.extend(
        f"forbidden literal {literal!r}"
        for literal in forbidden_literals
        if literal and literal.lower() in lowered
    )
    found.extend(f"{name} {m.group(0)!r}" for name, p in _PATTERNS for m in p.finditer(text))
    if found:
        reasons.append(f"no_literals: contains {'; '.join(found)}")

    candidate_grams = _ngrams(text, config.gold_sql_ngram)
    leaked = sum(1 for gold in gold_sqls if candidate_grams & _ngrams(gold, config.gold_sql_ngram))
    if leaked:
        reasons.append(
            f"no_gold_leak: shares {config.gold_sql_ngram} consecutive tokens with "
            f"{leaked} gold SQL quer{'y' if leaked == 1 else 'ies'}"
        )

    checks = {
        "size": size_ok,
        "not_duplicate": not similar,
        "no_literals": not found,
        "no_gold_leak": not leaked,
    }
    return Gate1Result(passed=all(checks.values()), checks=checks, reasons=reasons)
