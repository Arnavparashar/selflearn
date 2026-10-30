"""Read-only SQL access to a log database (PRD A2, A3, D5).

The agent's SQL is untrusted. Three layers keep it safe: the file is opened with ``mode=ro``, a
statement authorizer allows only reads, and a progress handler enforces a wall-clock timeout.
SQL problems never raise; they come back as ``SqlResult.error`` so the agent can see them.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from types import TracebackType
from typing import Self

from pydantic import BaseModel

SqlValue = int | float | str | bytes | None

_ALLOWED_ACTIONS = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
    }
)
_PROGRESS_INTERVAL = 1000  # SQLite VM instructions between timeout checks
_SUMMARY_CELL_CHARS = 100


class SqlResult(BaseModel):
    """Outcome of one query."""

    columns: list[str] = []
    rows: list[tuple[SqlValue, ...]] = []
    truncated: bool = False
    error: str | None = None
    elapsed_ms: float = 0.0


class ColumnInfo(BaseModel):
    """One column of a table."""

    name: str
    type: str
    notnull: bool
    pk: bool


def _authorize(
    action: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    source: str | None,
) -> int:
    """Allow reads only.

    Returns:
        ``SQLITE_OK`` for read actions, ``SQLITE_DENY`` for everything else.
    """
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def _quote_identifier(name: str) -> str:
    """Quote an identifier for SQL.

    Returns:
        The identifier wrapped in double quotes with embedded quotes doubled.
    """
    return '"' + name.replace('"', '""') + '"'


class ReadOnlyDatabase:
    """A SQLite file opened read-only with a query authorizer, row cap and timeout."""

    def __init__(self, path: Path, max_rows: int, timeout_s: float) -> None:
        """Open the database.

        Args:
            path: SQLite file.
            max_rows: Maximum rows returned per query.
            timeout_s: Wall-clock limit per query, in seconds.

        Raises:
            FileNotFoundError: If ``path`` does not exist.
        """
        if not path.is_file():
            msg = f"Database not found: {path}"
            raise FileNotFoundError(msg)
        self.path = path
        self.max_rows = max_rows
        self.timeout_s = timeout_s
        self._con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)

    def __enter__(self) -> Self:
        """Enter the context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the connection."""
        self.close()

    def close(self) -> None:
        """Close the connection."""
        self._con.close()

    def run_sql(self, query: str) -> SqlResult:
        """Run one read-only statement.

        Args:
            query: A single SQL statement.

        Returns:
            Rows (capped at ``max_rows``) or an ``error`` message. Never raises for SQL problems.
        """
        start = time.monotonic()
        deadline = start + self.timeout_s
        timed_out = False

        def check_deadline() -> int:
            nonlocal timed_out
            if time.monotonic() > deadline:
                timed_out = True
                return 1
            return 0

        self._con.set_authorizer(_authorize)
        self._con.set_progress_handler(check_deadline, _PROGRESS_INTERVAL)
        try:
            cursor = self._con.execute(query)
            columns = [d[0] for d in cursor.description] if cursor.description else []
            fetched = cursor.fetchmany(self.max_rows + 1)
        except sqlite3.Error as exc:
            message = f"query timed out after {self.timeout_s}s" if timed_out else str(exc)
            return SqlResult(error=message, elapsed_ms=(time.monotonic() - start) * 1000)
        finally:
            self._con.set_progress_handler(None, 0)
            self._con.set_authorizer(None)

        return SqlResult(
            columns=columns,
            rows=[tuple(row) for row in fetched[: self.max_rows]],
            truncated=len(fetched) > self.max_rows,
            elapsed_ms=(time.monotonic() - start) * 1000,
        )

    def list_tables(self) -> list[str]:
        """List user tables.

        Returns:
            Table names in alphabetical order.
        """
        cursor = self._con.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [row[0] for row in cursor.fetchall()]

    def _require_table(self, name: str) -> None:
        """Raise ``ValueError`` unless ``name`` is an existing table."""
        if name not in self.list_tables():
            msg = f"Unknown table: {name!r}"
            raise ValueError(msg)

    def describe_table(self, name: str) -> list[ColumnInfo]:
        """Describe a table's columns.

        Args:
            name: Table name; must exist.

        Returns:
            Columns in declaration order.

        Raises:
            ValueError: If the table does not exist.
        """
        self._require_table(name)
        cursor = self._con.execute(
            'SELECT name, type, "notnull", pk FROM pragma_table_info(?)', (name,)
        )
        return [
            ColumnInfo(name=row[0], type=row[1], notnull=bool(row[2]), pk=bool(row[3]))
            for row in cursor.fetchall()
        ]

    def sample_rows(self, name: str, n: int = 3) -> SqlResult:
        """Return the first ``n`` rows of a table.

        Args:
            name: Table name; must exist.
            n: Number of rows.

        Returns:
            The query result.

        Raises:
            ValueError: If the table does not exist.
        """
        self._require_table(name)
        query = f"SELECT * FROM {_quote_identifier(name)} LIMIT {int(n)}"  # noqa: S608 - name validated against sqlite_master
        return self.run_sql(query)

    def schema_summary(self) -> str:
        """Describe every table with its columns, types and 3 sample rows.

        Returns:
            Deterministic text for the agent prompt. Long cell values are shortened.
        """
        lines: list[str] = []
        for table in self.list_tables():
            columns = self.describe_table(table)
            lines.append(f"TABLE {table}")
            lines.extend(f"  {col.name} {col.type}" for col in columns)
            lines.append("  sample rows:")
            lines.extend(f"    {_format_row(row)}" for row in self.sample_rows(table, 3).rows)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def _format_row(row: tuple[SqlValue, ...]) -> str:
    """Render a row on one line, shortening long strings."""
    cells = []
    for value in row:
        if isinstance(value, str) and len(value) > _SUMMARY_CELL_CHARS:
            value = value[:_SUMMARY_CELL_CHARS] + "..."
        cells.append(repr(value))
    return "(" + ", ".join(cells) + ")"
