"""The agent's tools over a read-only log database (PRD C4, A2, A3).

Four tools explore the data; ``submit_answer`` ends the run and is handled by the runtime. Every
failure (bad arguments, unknown table, SQL error) comes back as an observation string, never as
an exception, so the agent can see it and react.
"""

from __future__ import annotations

from typing import Any

from huntloop.tools.sql import ReadOnlyDatabase, SqlResult, SqlValue

MAX_CELL_CHARS = 200
MAX_SAMPLE_ROWS = 10
DEFAULT_SAMPLE_ROWS = 3
EXPLORE_TOOLS = ("list_tables", "describe_table", "sample_rows", "run_sql")
SUBMIT_TOOL = "submit_answer"


def _tool(
    name: str, description: str, properties: dict[str, Any], required: list[str]
) -> dict[str, Any]:
    """Build one OpenAI-format tool definition."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


TOOL_SPECS: list[dict[str, Any]] = [
    _tool("list_tables", "List the tables in the database.", {}, []),
    _tool(
        "describe_table",
        "Show the columns and types of one table.",
        {"table": {"type": "string", "description": "Table name."}},
        ["table"],
    ),
    _tool(
        "sample_rows",
        "Show the first rows of one table.",
        {
            "table": {"type": "string", "description": "Table name."},
            "n": {"type": "integer", "description": f"Rows to show (1 to {MAX_SAMPLE_ROWS})."},
        },
        ["table"],
    ),
    _tool(
        "run_sql",
        "Run one read-only SELECT statement and see the result.",
        {"query": {"type": "string", "description": "A single SELECT statement."}},
        ["query"],
    ),
    _tool(
        SUBMIT_TOOL,
        "Submit the final answer as ONE SELECT statement. It is run once and compared with the "
        "expected result. This ends the run.",
        {"sql": {"type": "string", "description": "The final SELECT statement."}},
        ["sql"],
    ),
]


def _cell(value: SqlValue) -> str:
    """Render one result cell on a single line, shortening long text."""
    if value is None:
        return "NULL"
    text = value.hex() if isinstance(value, bytes) else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > MAX_CELL_CHARS:
        text = text[:MAX_CELL_CHARS] + "..."
    return text


def format_result(result: SqlResult, max_chars: int) -> str:
    """Render a query result as a compact text table.

    Args:
        result: The query result.
        max_chars: Cap on the length of the text. Rows that do not fit are dropped and the
            footer says how many were shown.

    Returns:
        The error text for a failed query, otherwise a header line, one line per row and a
        footer with the row count.
    """
    if result.error is not None:
        return f"SQL error: {result.error}"
    header = " | ".join(result.columns)
    if not result.rows:
        return f"{header}\n(0 rows)"
    lines = [header]
    used = len(header)
    shown = 0
    for row in result.rows:
        line = " | ".join(_cell(v) for v in row)
        if used + len(line) + 1 > max_chars:
            break
        lines.append(line)
        used += len(line) + 1
        shown += 1
    total = len(result.rows)
    plus = "+" if result.truncated else ""
    if shown < total:
        footer = f"({shown} of {total}{plus} rows shown; output cut at {max_chars} characters)"
    else:
        footer = f"({total}{plus} rows" + (", result cap reached)" if plus else ")")
    return "\n".join([*lines, footer])


class Toolbox:
    """Executes the exploration tools against one database."""

    def __init__(self, db: ReadOnlyDatabase, max_chars: int) -> None:
        """Create a toolbox.

        Args:
            db: The read-only database for the task.
            max_chars: Cap on the length of each observation.
        """
        self._db = db
        self._max_chars = max_chars

    def _cap(self, text: str) -> str:
        """Cut text to the observation limit."""
        if len(text) <= self._max_chars:
            return text
        return text[: self._max_chars] + "\n...[cut]"

    def execute(self, name: str, args: dict[str, object]) -> str:
        """Run one exploration tool.

        Args:
            name: Tool name; one of ``EXPLORE_TOOLS``.
            args: Parsed arguments.

        Returns:
            The observation text. Problems are reported as text starting with ``Error:``.
        """
        if name == "list_tables":
            return ", ".join(self._db.list_tables())
        if name == "describe_table":
            table = args.get("table")
            if not isinstance(table, str):
                return "Error: describe_table needs a string argument 'table'."
            try:
                columns = self._db.describe_table(table)
            except ValueError as exc:
                return f"Error: {exc}"
            return self._cap("\n".join(f"{c.name} {c.type}" for c in columns))
        if name == "sample_rows":
            table = args.get("table")
            n = args.get("n", DEFAULT_SAMPLE_ROWS)
            if not isinstance(table, str) or isinstance(n, bool) or not isinstance(n, int):
                return "Error: sample_rows needs a string 'table' and an optional integer 'n'."
            try:
                result = self._db.sample_rows(table, max(1, min(n, MAX_SAMPLE_ROWS)))
            except ValueError as exc:
                return f"Error: {exc}"
            return format_result(result, self._max_chars)
        if name == "run_sql":
            query = args.get("query")
            if not isinstance(query, str) or not query.strip():
                return "Error: run_sql needs a string argument 'query'."
            return format_result(self._db.run_sql(query), self._max_chars)
        return f"Error: unknown tool '{name}'."
