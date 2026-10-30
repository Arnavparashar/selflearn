"""Compare a submitted result set with the gold result set (PRD V1, V2, V3).

The verifier only receives result rows, never SQL text, so it cannot leak gold SQL to the agent.
Column names are ignored; only values matter.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel

NormValue = int | float | str | None
NormRow = tuple[NormValue, ...]

_FLOAT_DECIMALS = 6


class VerificationResult(BaseModel):
    """Verdict and row-level scores for one submitted result."""

    passed: bool
    precision: float
    recall: float
    f1: float


def normalize_value(value: object) -> NormValue:
    """Normalize one cell so equal values compare equal across types.

    Args:
        value: A raw SQLite value.

    Returns:
        ``None`` stays ``None``; bools become ints; integral floats become ints; other floats are
        rounded to 6 decimals; strings are stripped; bytes become a hex string.

    Raises:
        TypeError: If the value type is not a SQLite value type.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        rounded = round(value, _FLOAT_DECIMALS)
        return int(rounded) if rounded.is_integer() else rounded
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bytes):
        return value.hex()
    msg = f"Unsupported value type: {type(value).__name__}"
    raise TypeError(msg)


def normalize_rows(rows: Sequence[Sequence[object]]) -> list[NormRow]:
    """Normalize every cell of every row.

    Args:
        rows: Result rows.

    Returns:
        Rows of normalized values, in the original order.
    """
    return [tuple(normalize_value(v) for v in row) for row in rows]


def _widths(rows: Sequence[Sequence[object]]) -> set[int]:
    """Return the set of row lengths."""
    return {len(row) for row in rows}


def verify(
    submitted: Sequence[Sequence[object]],
    gold: Sequence[Sequence[object]],
    *,
    ordered: bool,
) -> VerificationResult:
    """Score a submitted result against the gold result.

    Args:
        submitted: Rows the agent submitted.
        gold: Gold rows.
        ordered: Whether row order matters for passing.

    Returns:
        The verdict plus row-level precision, recall and F1 (multiset intersection). A column count
        mismatch fails with all scores 0.
    """
    sub_width, gold_width = _widths(submitted), _widths(gold)
    if submitted and gold and (sub_width != gold_width or len(sub_width) > 1):
        return VerificationResult(passed=False, precision=0.0, recall=0.0, f1=0.0)

    sub_rows, gold_rows = normalize_rows(submitted), normalize_rows(gold)
    if not sub_rows and not gold_rows:
        return VerificationResult(passed=True, precision=1.0, recall=1.0, f1=1.0)

    passed = sub_rows == gold_rows if ordered else Counter(sub_rows) == Counter(gold_rows)
    overlap = sum((Counter(sub_rows) & Counter(gold_rows)).values())
    precision = overlap / len(sub_rows) if sub_rows else 0.0
    recall = overlap / len(gold_rows) if gold_rows else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return VerificationResult(passed=passed, precision=precision, recall=recall, f1=f1)


def _canonical(rows: Sequence[NormRow]) -> str:
    """Serialize rows as canonical JSON."""
    return json.dumps(rows, sort_keys=True, separators=(",", ":"))


def result_hash(rows: Sequence[Sequence[object]], *, ordered: bool) -> str:
    """Hash a result set.

    Args:
        rows: Result rows.
        ordered: If false, rows are sorted first so row order does not change the hash.

    Returns:
        SHA-256 hex digest of the canonical JSON of the normalized rows.
    """
    normalized = normalize_rows(rows)
    if not ordered:
        normalized.sort(key=lambda row: _canonical([row]))
    return hashlib.sha256(_canonical(normalized).encode("utf-8")).hexdigest()
