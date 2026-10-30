"""Tests for huntloop.tools.sql."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from huntloop.tools.sql import ReadOnlyDatabase


@pytest.fixture
def db(sample_db: Path) -> Iterator[ReadOnlyDatabase]:
    with ReadOnlyDatabase(sample_db, max_rows=100, timeout_s=5) as database:
        yield database


def _count(path: Path) -> int:
    con = sqlite3.connect(path)
    try:
        return int(con.execute("SELECT count(*) FROM people").fetchone()[0])
    finally:
        con.close()


def test_select_works(db: ReadOnlyDatabase) -> None:
    result = db.run_sql("SELECT id, name FROM people ORDER BY id")
    assert result.error is None
    assert result.columns == ["id", "name"]
    assert result.rows[0] == (1, "ann")
    assert len(result.rows) == 5
    assert not result.truncated


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ReadOnlyDatabase(tmp_path / "nope.sqlite", max_rows=10, timeout_s=1)


@pytest.mark.parametrize(
    "query",
    [
        "INSERT INTO people VALUES (9, 'x', 1.0)",
        "UPDATE people SET name = 'x'",
        "DELETE FROM people",
        "DROP TABLE people",
        "ATTACH DATABASE ':memory:' AS other",
        "PRAGMA writable_schema = 1",
        "CREATE TABLE t (x)",
    ],
)
def test_writes_are_denied_and_change_nothing(
    db: ReadOnlyDatabase, sample_db: Path, query: str
) -> None:
    result = db.run_sql(query)
    assert result.error is not None
    assert _count(sample_db) == 5
    assert db.list_tables() == ["people"]


def test_authorizer_is_removed_after_call(db: ReadOnlyDatabase) -> None:
    db.run_sql("DELETE FROM people")
    # Internal helpers use PRAGMA, which the authorizer would deny if it were still installed.
    assert db.describe_table("people")


def test_multiple_statements_return_error(db: ReadOnlyDatabase) -> None:
    result = db.run_sql("SELECT 1; SELECT 2")
    assert result.error is not None


def test_syntax_error_returns_error(db: ReadOnlyDatabase) -> None:
    result = db.run_sql("SELEC nonsense")
    assert result.error is not None
    assert result.rows == []


def test_empty_query_returns_empty_result(db: ReadOnlyDatabase) -> None:
    result = db.run_sql("")
    assert result.error is None
    assert result.rows == []


def test_infinite_recursive_cte_times_out(sample_db: Path) -> None:
    with ReadOnlyDatabase(sample_db, max_rows=100, timeout_s=0.3) as database:
        result = database.run_sql(
            "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT count(*) FROM c"
        )
        assert result.error is not None
        assert "timed out" in result.error
        # The handler is removed, so the connection is usable again.
        assert database.run_sql("SELECT 1").error is None


def test_row_cap_and_truncated(sample_db: Path) -> None:
    with ReadOnlyDatabase(sample_db, max_rows=2, timeout_s=5) as database:
        result = database.run_sql("SELECT id FROM people ORDER BY id")
        assert len(result.rows) == 2
        assert result.truncated
        exact = database.run_sql("SELECT id FROM people WHERE id <= 2")
        assert len(exact.rows) == 2
        assert not exact.truncated


def test_describe_table(db: ReadOnlyDatabase) -> None:
    columns = db.describe_table("people")
    assert [c.name for c in columns] == ["id", "name", "score"]
    assert columns[0].pk
    assert columns[1].type == "TEXT"


def test_bad_table_name_raises(db: ReadOnlyDatabase) -> None:
    with pytest.raises(ValueError, match="Unknown table"):
        db.describe_table("people; DROP TABLE people")
    with pytest.raises(ValueError, match="Unknown table"):
        db.sample_rows("nope")


def test_sample_rows(db: ReadOnlyDatabase) -> None:
    result = db.sample_rows("people", 2)
    assert len(result.rows) == 2


def test_schema_summary_is_deterministic(db: ReadOnlyDatabase) -> None:
    first = db.schema_summary()
    assert first == db.schema_summary()
    assert "TABLE people" in first
    assert "name TEXT" in first
    assert "(1, 'ann', 1.5)" in first


def test_schema_summary_shortens_long_cells(tmp_path: Path) -> None:
    path = tmp_path / "long.sqlite"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (x TEXT)")
    con.execute("INSERT INTO t VALUES (?)", ("a" * 500,))
    con.commit()
    con.close()
    with ReadOnlyDatabase(path, max_rows=10, timeout_s=1) as database:
        summary = database.schema_summary()
    assert "a" * 500 not in summary
    assert "..." in summary
