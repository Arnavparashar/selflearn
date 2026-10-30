"""Memory item model (PRD M1 to M3, U1 to U3; PRD section 8).

A memory item is either a ``lesson`` (advice in text) or a ``skill`` (a parameterized SQL
template). Every item links to the traces it came from.
"""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

_PLACEHOLDER = re.compile(r"\{(\w+)\}")

Kind = Literal["lesson", "skill"]
Bucket = Literal["tool_usage", "reasoning", "planning", "one_off"]


class MemoryItem(BaseModel):
    """One lesson or skill the agent can retrieve."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Kind
    title: str
    description: str
    content: str
    bucket: Bucket
    attack_tactics: list[str] = []
    source_traces: list[str] = Field(min_length=1)
    params: list[str] = []
    sql_template: str | None = None

    @model_validator(mode="after")
    def _check_kind_fields(self) -> Self:
        """Validate the fields that depend on ``kind``.

        A skill needs a SQL template (which is also its ``content``), and its ``{param}``
        placeholders must match ``params`` exactly. A lesson has neither.

        Raises:
            ValueError: If the fields do not fit the kind.
        """
        if self.kind == "lesson":
            if self.params or self.sql_template is not None:
                msg = "a lesson must not have params or a sql_template"
                raise ValueError(msg)
            return self
        if not self.sql_template:
            msg = "a skill requires a sql_template"
            raise ValueError(msg)
        if self.content != self.sql_template:
            msg = "a skill's content must equal its sql_template"
            raise ValueError(msg)
        placeholders = set(_PLACEHOLDER.findall(self.sql_template))
        declared = set(self.params)
        if len(self.params) != len(declared):
            msg = "params contains duplicates"
            raise ValueError(msg)
        missing = sorted(placeholders - declared)
        extra = sorted(declared - placeholders)
        if missing:
            msg = f"placeholders missing from params: {missing}"
            raise ValueError(msg)
        if extra:
            msg = f"params not used in the template: {extra}"
            raise ValueError(msg)
        return self
