"""The agent's system prompt and memory rendering (PRD A4).

All prompt text lives here. Change ``PROMPT_VERSION`` whenever the wording changes, so every
trace says which prompt produced it.
"""

from __future__ import annotations

from collections.abc import Sequence

from huntloop.memory.models import MemoryItem

PROMPT_VERSION = "v1"

_CHARS_PER_TOKEN = 4

_SYSTEM_TEMPLATE = """\
You are a threat hunting analyst. You answer one question about Windows security logs by writing \
SQL for a SQLite database. The logs come from a recorded attack simulation and also contain \
normal background activity.

Database schema (tables, columns, three sample rows each):
{schema}
How to work:
- Call exactly one tool per step. Tools: list_tables, describe_table, sample_rows, run_sql, \
submit_answer.
- Explore the data with run_sql before you answer. Statements are read-only; only SELECT works.
- Check each result against the question: the right rows, no unrelated rows, and the right \
columns.
- When you are confident, call submit_answer with ONE final SELECT statement. It is run once \
and compared with the expected result. The run ends there, so you cannot correct it afterwards.
- The final SELECT must return exactly the columns the question asks for, in the order the \
question gives them, and nothing else. Do not add extra columns.
- Keep your own text short. Act through tool calls.
{memory}"""

_MEMORY_HEADER = "\nNotes from earlier tasks (they may help; check them against the data):\n"


def estimate_tokens(text: str) -> int:
    """Estimate the token count of text as characters divided by four (rounded up).

    Args:
        text: Any text.

    Returns:
        The estimate; zero for empty text.
    """
    return -(-len(text) // _CHARS_PER_TOKEN)


def _render_item(item: MemoryItem) -> str:
    """Render one memory item as a bullet line."""
    if item.kind == "skill":
        params = ", ".join(item.params)
        return f"- Skill '{item.title}' (parameters: {params}): {item.sql_template}"
    return f"- {item.title}: {item.content}"


def render_memory(items: Sequence[MemoryItem], token_budget: int) -> tuple[str, list[str]]:
    """Render memory items for the prompt, within a token budget.

    Items are taken in the order given (the caller ranks them). An item that would push the
    section over the budget is skipped, and later, smaller items may still fit.

    Args:
        items: Memory items, best first.
        token_budget: Maximum estimated tokens for the whole section, header included.

    Returns:
        ``(section, ids)``: the text to put in the prompt and the ids of the items it contains.
        The text is empty, and ids empty, when there are no items or none fits.
    """
    used = estimate_tokens(_MEMORY_HEADER)
    lines: list[str] = []
    ids: list[str] = []
    for item in items:
        line = _render_item(item)
        cost = estimate_tokens(line + "\n")
        if used + cost > token_budget:
            continue
        used += cost
        lines.append(line)
        ids.append(item.id)
    if not lines:
        return "", []
    return _MEMORY_HEADER + "\n".join(lines) + "\n", ids


def build_system_prompt(schema_summary: str, memory_section: str = "") -> str:
    """Build the system prompt.

    Args:
        schema_summary: The dataset's ``schema_summary()`` text.
        memory_section: Output of ``render_memory``; empty to leave the section out.

    Returns:
        The full system prompt.
    """
    return _SYSTEM_TEMPLATE.format(schema=schema_summary, memory=memory_section)
