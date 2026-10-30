"""Task and split models plus file helpers (PRD D3, D4; PRD section 5.3 and 5.4)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

Tier = Literal["easy", "medium", "hard"]


class Task(BaseModel):
    """One hunting question with its gold query and gold result hash."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    dataset: str
    attack_tactic: str
    tier: Tier
    question: str
    gold_sql: str
    ordered: bool = False
    gold_result_hash: str = ""
    notes: str = ""


class Splits(BaseModel):
    """Fixed task id lists for the three splits."""

    model_config = ConfigDict(extra="forbid")

    learning: list[str]
    regression: list[str]
    test: list[str]

    def all_ids(self) -> list[str]:
        """List every id across the splits, in split order, duplicates included.

        Returns:
            The concatenated id lists.
        """
        return [*self.learning, *self.regression, *self.test]


def load_tasks(path: Path) -> list[Task]:
    """Read tasks from a JSON-lines file.

    Args:
        path: Tasks file, one JSON object per line. Blank lines are ignored.

    Returns:
        The tasks in file order.
    """
    return [
        Task.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def save_tasks(path: Path, tasks: list[Task]) -> None:
    """Write tasks to a JSON-lines file.

    Args:
        path: Destination file; parent folders are created.
        tasks: Tasks to write, one per line.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(task.model_dump(), ensure_ascii=False) for task in tasks]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def load_splits(path: Path) -> Splits:
    """Read the splits file.

    Args:
        path: ``splits.json``.

    Returns:
        The parsed splits.
    """
    return Splits.model_validate_json(path.read_text(encoding="utf-8"))
