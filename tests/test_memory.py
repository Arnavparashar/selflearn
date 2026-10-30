"""Tests for huntloop.memory."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from huntloop.memory.models import MemoryItem
from huntloop.memory.store import MemoryStore


def _lesson(item_id: str = "mem_1", **kw: Any) -> MemoryItem:
    fields: dict[str, Any] = {
        "id": item_id,
        "kind": "lesson",
        "title": "Check parent chain",
        "description": "Credential dumping is often spawned by a renamed tool",
        "content": "Join process_events to itself on parent_process_id before answering.",
        "bucket": "planning",
        "attack_tactics": ["TA0006"],
        "source_traces": ["run_a", "run_b"],
    }
    fields.update(kw)
    return MemoryItem.model_validate(fields)


def _skill(item_id: str = "skill_1", **kw: Any) -> MemoryItem:
    template = "SELECT * FROM process_events WHERE host = '{host}' AND process_id = {process_id}"
    fields: dict[str, Any] = {
        "id": item_id,
        "kind": "skill",
        "title": "Find process",
        "description": "Look up one process by host and pid",
        "content": template,
        "bucket": "tool_usage",
        "source_traces": ["run_c"],
        "params": ["host", "process_id"],
        "sql_template": template,
    }
    fields.update(kw)
    return MemoryItem.model_validate(fields)


@pytest.fixture
def store(tmp_path: Path) -> Iterator[MemoryStore]:
    with MemoryStore(tmp_path / "nested" / "store.sqlite") as memory:
        yield memory


# --- model validation ---------------------------------------------------------------------------


def test_valid_items() -> None:
    assert _lesson().kind == "lesson"
    assert _skill().params == ["host", "process_id"]


def test_source_traces_required() -> None:
    with pytest.raises(ValidationError):
        _lesson(source_traces=[])


def test_skill_missing_param() -> None:
    with pytest.raises(ValidationError, match="missing from params"):
        _skill(params=["host"])


def test_skill_extra_param() -> None:
    with pytest.raises(ValidationError, match="not used in the template"):
        _skill(params=["host", "process_id", "depth"])


def test_skill_duplicate_param() -> None:
    template = "SELECT {a} FROM t"
    with pytest.raises(ValidationError, match="duplicates"):
        _skill(params=["a", "a"], sql_template=template, content=template)


def test_skill_requires_template_equal_to_content() -> None:
    with pytest.raises(ValidationError, match="requires a sql_template"):
        _skill(sql_template=None, params=[])
    with pytest.raises(ValidationError, match="must equal"):
        _skill(content="something else")


def test_lesson_rejects_skill_fields() -> None:
    with pytest.raises(ValidationError, match="lesson must not"):
        _lesson(params=["x"])
    with pytest.raises(ValidationError, match="lesson must not"):
        _lesson(sql_template="SELECT 1")


def test_unknown_field_rejected() -> None:
    with pytest.raises(ValidationError):
        _lesson(surprise=1)


# --- versioning ---------------------------------------------------------------------------------


def test_empty_store(store: MemoryStore) -> None:
    assert store.current_version() == 0
    assert store.list_items() == []
    assert store.item_versions() == {}


def test_apply_and_list(store: MemoryStore) -> None:
    version = store.apply([_lesson("b"), _lesson("a")], [], "first")
    assert version == 1
    assert store.current_version() == 1
    assert [i.id for i in store.list_items()] == ["a", "b"]
    assert [i.id for i in store.list_items(1)] == ["a", "b"]


def test_item_update_creates_new_item_version(store: MemoryStore) -> None:
    store.apply([_lesson("a"), _lesson("b")], [], "first")
    store.apply([_lesson("a", content="Walk up two levels.")], [], "update a")
    assert store.item_versions() == {"a": 2, "b": 1}
    assert store.item_versions(1) == {"a": 1, "b": 1}
    assert next(i for i in store.list_items() if i.id == "a").content == "Walk up two levels."
    assert next(i for i in store.list_items(1) if i.id == "a").content.startswith("Join")


def test_removal(store: MemoryStore) -> None:
    store.apply([_lesson("a"), _lesson("b")], [], "first")
    store.apply([], ["a"], "drop a")
    assert [i.id for i in store.list_items()] == ["b"]
    assert [i.id for i in store.list_items(1)] == ["a", "b"]


def test_invalid_apply_writes_nothing(store: MemoryStore) -> None:
    store.apply([_lesson("a")], [], "first")
    with pytest.raises(ValueError, match="twice"):
        store.apply([_lesson("x"), _lesson("x")], [], "bad")
    with pytest.raises(ValueError, match="not in the current version"):
        store.apply([_lesson("x")], ["ghost"], "bad")
    with pytest.raises(ValueError, match="both added and removed"):
        store.apply([_lesson("a")], ["a"], "bad")
    assert store.current_version() == 1
    assert store.item_versions() == {"a": 1}


def test_unknown_version_raises(store: MemoryStore) -> None:
    with pytest.raises(ValueError, match="Unknown store version"):
        store.list_items(5)
    with pytest.raises(ValueError, match="Unknown store version"):
        store.rollback(5, "nope")
    with pytest.raises(ValueError, match="Unknown store version"):
        store.list_items(-1)


def test_rollback_restores_membership_and_keeps_history(store: MemoryStore) -> None:
    store.apply([_lesson("a"), _lesson("b")], [], "v1")
    store.apply([_lesson("a", content="changed")], ["b"], "v2")
    new_version = store.rollback(1, "undo v2")
    assert new_version == 3
    assert store.current_version() == 3
    restored = store.list_items()
    assert [i.id for i in restored] == ["a", "b"]
    assert restored[0].content.startswith("Join")
    # History is intact.
    assert [i.id for i in store.list_items(2)] == ["a"]
    assert store.item_versions(2) == {"a": 2}
    assert store.item_versions(3) == {"a": 1, "b": 1}


def test_rollback_to_zero_gives_empty_store(store: MemoryStore) -> None:
    store.apply([_lesson("a")], [], "v1")
    assert store.rollback(0, "reset") == 2
    assert store.list_items() == []
    assert len(store.list_items(1)) == 1


def test_update_after_rollback_gets_fresh_item_version(store: MemoryStore) -> None:
    store.apply([_lesson("a")], [], "v1")
    store.apply([_lesson("a", content="two")], [], "v2")
    store.rollback(1, "back")
    store.apply([_lesson("a", content="three")], [], "v4")
    assert store.item_versions() == {"a": 3}


def test_persistence(tmp_path: Path) -> None:
    path = tmp_path / "m.sqlite"
    with MemoryStore(path) as first:
        first.apply([_lesson("a")], [], "v1")
    with MemoryStore(path) as second:
        assert second.current_version() == 1
        assert [i.id for i in second.list_items()] == ["a"]


# --- search -------------------------------------------------------------------------------------


def test_search_ranks_relevant_item_first(store: MemoryStore) -> None:
    store.apply(
        [
            _lesson(
                "dump",
                title="LSASS dump detection",
                description="Find credential dumping",
                content="Look for rundll32 comsvcs MiniDump on lsass",
            ),
            _lesson(
                "reg",
                title="Registry persistence",
                description="Run keys",
                content="Check registry_events for Run key writes",
            ),
            _lesson("other", title="Unrelated", description="x", content="nothing here"),
        ],
        [],
        "seed",
    )
    results = store.search("how was lsass dumped with comsvcs", 5)
    assert results[0].id == "dump"
    assert "other" not in [r.id for r in results]
    assert len(store.search("registry lsass", 1)) == 1


def test_search_only_sees_current_version(store: MemoryStore) -> None:
    store.apply([_lesson("a", title="alpha topic"), _lesson("b", title="beta topic")], [], "v1")
    store.apply([], ["a"], "drop a")
    assert [r.id for r in store.search("alpha", 5)] == []
    assert [r.id for r in store.search("beta", 5)] == ["b"]
    # Rolling back brings the dropped item back into search.
    store.rollback(1, "restore")
    assert [r.id for r in store.search("alpha", 5)] == ["a"]


def test_search_ignores_old_item_versions(store: MemoryStore) -> None:
    store.apply([_lesson("a", content="oldword")], [], "v1")
    store.apply([_lesson("a", content="newword")], [], "v2")
    assert store.search("oldword", 5) == []
    assert [r.id for r in store.search("newword", 5)] == ["a"]


@pytest.mark.parametrize(
    "query",
    [
        'she said "hello',
        "foo AND bar OR NOT baz",
        "col:value NEAR(a b)",
        "a* (b",
        "'; DROP TABLE memory_fts; --",
        "   ",
        "",
        "!!!",
    ],
)
def test_search_survives_hostile_queries(store: MemoryStore, query: str) -> None:
    store.apply([_lesson("a", content="foo bar baz hello")], [], "v1")
    assert isinstance(store.search(query, 5), list)
    assert store.current_version() == 1


def test_empty_query_and_zero_top_k_return_nothing(store: MemoryStore) -> None:
    store.apply([_lesson("a")], [], "v1")
    assert store.search("", 5) == []
    assert store.search("parent", 0) == []


def test_search_finds_skills(store: MemoryStore) -> None:
    store.apply([_skill()], [], "v1")
    assert [r.id for r in store.search("process_events host", 5)] == ["skill_1"]
