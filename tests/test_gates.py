"""Tests for huntloop.gates.quality."""

from __future__ import annotations

from typing import Any

import pytest

from huntloop.config import GatesConfig
from huntloop.gates.quality import check_quality
from huntloop.memory.models import MemoryItem

CONFIG = GatesConfig(max_item_chars=300, near_duplicate_jaccard=0.85, gold_sql_ngram=8)

GOLD = (
    "SELECT DISTINCT p.parent_process_name FROM raw_events r JOIN process_events p "
    "ON p.process_id = r.pid WHERE r.windows_event_id = 10"
)


def _item(item_id: str = "cand", **kw: Any) -> MemoryItem:
    fields: dict[str, Any] = {
        "id": item_id,
        "kind": "lesson",
        "title": "Walk the parent chain",
        "description": "Dumping tools are often launched by a script host",
        "content": "Join process_events to itself on parent_process_id and go up two levels.",
        "bucket": "planning",
        "source_traces": ["run_1"],
    }
    fields.update(kw)
    return MemoryItem.model_validate(fields)


def _run(candidate: MemoryItem, existing: list[MemoryItem] | None = None, **kw: Any):
    args: dict[str, Any] = {"forbidden_literals": [], "gold_sqls": [GOLD], "config": CONFIG}
    args.update(kw)
    return check_quality(candidate, existing or [], **args)


def test_clean_candidate_passes() -> None:
    result = _run(_item())
    assert result.passed
    assert result.checks == {
        "size": True,
        "not_duplicate": True,
        "no_literals": True,
        "no_gold_leak": True,
    }
    assert result.reasons == []


# --- size ---------------------------------------------------------------------------------------


def test_size_fails_when_too_long() -> None:
    result = _run(_item(content="x " * 200))
    assert result.checks["size"] is False
    assert not result.passed
    assert "size" in result.reasons[0]


def test_size_boundary_is_inclusive() -> None:
    description = "d" * 100
    content = "c" * 200
    assert _run(_item(description=description, content=content)).checks["size"] is True
    assert _run(_item(description=description, content=content + "c")).checks["size"] is False


# --- duplicates ---------------------------------------------------------------------------------


def test_duplicate_detected() -> None:
    existing = _item("old", description="different words entirely")
    result = _run(_item("new"), [existing])
    assert result.checks["not_duplicate"] is False
    assert "old" in result.reasons[0]


def test_dissimilar_item_is_not_duplicate() -> None:
    other = _item(
        "old", title="Registry run keys", content="Check registry_events for persistence writes."
    )
    assert _run(_item("new"), [other]).checks["not_duplicate"] is True


def test_update_of_same_id_is_not_a_duplicate_of_itself() -> None:
    assert _run(_item("same"), [_item("same")]).checks["not_duplicate"] is True


def test_similarity_threshold_is_respected() -> None:
    loose = GatesConfig(max_item_chars=300, near_duplicate_jaccard=1.01, gold_sql_ngram=8)
    assert _run(_item("new"), [_item("old")], config=loose).checks["not_duplicate"] is True


# --- literals -----------------------------------------------------------------------------------


def test_forbidden_literal_detected_case_insensitively() -> None:
    result = _run(
        _item(content="The attacker used WORKSTATION5 to move."),
        forbidden_literals=["workstation5"],
    )
    assert result.checks["no_literals"] is False
    assert "workstation5" in result.reasons[0]


def test_empty_forbidden_literal_is_ignored() -> None:
    assert _run(_item(), forbidden_literals=[""]).checks["no_literals"] is True


@pytest.mark.parametrize(
    "text",
    [
        "Connect to 10.10.10.5 first",
        "Process guid {d273d0f0-e867-5f64-1300-000000000800} matters",
        "Look at 2020-10-18 23:50:05.910 exactly",
        "At 2020-10-18T23:50:05Z it ran",
    ],
)
def test_pattern_literals_detected(text: str) -> None:
    assert _run(_item(content=text)).checks["no_literals"] is False


@pytest.mark.parametrize(
    "text",
    ["Version 1.2.3 of the tool", "Use ts BETWEEN a window", "Port 4444 and pid 756"],
)
def test_ordinary_numbers_are_not_flagged(text: str) -> None:
    assert _run(_item(content=text)).checks["no_literals"] is True


# --- gold leak ----------------------------------------------------------------------------------


def test_gold_sql_fragment_detected() -> None:
    fragment = (
        "select distinct p.parent_process_name  FROM raw_events r\n"
        " JOIN process_events p ON p.process_id"
    )
    result = _run(_item(content=f"Try: {fragment}"))
    assert result.checks["no_gold_leak"] is False
    assert "gold SQL" in result.reasons[0]


def test_short_overlap_with_gold_is_fine() -> None:
    assert _run(_item(content="Use JOIN process_events p ON p.process_id")).checks["no_gold_leak"]


def test_gold_leak_counts_every_leaking_query() -> None:
    result = _run(_item(content=GOLD), gold_sqls=[GOLD, GOLD, "SELECT 1"])
    assert "2 gold SQL queries" in result.reasons[0]


# --- all checks run -----------------------------------------------------------------------------


def test_multiple_failures_reported_together() -> None:
    candidate = _item("new", content=GOLD + " -- host 10.1.1.1 " + "pad " * 80)
    result = _run(candidate, [_item("old", content=GOLD + " -- host 10.1.1.1 " + "pad " * 80)])
    assert result.checks == {
        "size": False,
        "not_duplicate": False,
        "no_literals": False,
        "no_gold_leak": False,
    }
    assert len(result.reasons) == 4
    assert not result.passed
