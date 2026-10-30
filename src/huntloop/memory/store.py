"""Versioned memory and skill store with full-text search (PRD M1 to M3, U1 to U3).

Each store version is a full snapshot of which item versions are active. History is never
deleted: changing or removing an item creates a new store version, and a rollback is itself a new
version whose membership copies an earlier one.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from huntloop.memory.models import MemoryItem

_TOKEN = re.compile(r"\w+")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_item_versions (
    item_id TEXT NOT NULL,
    item_version INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (item_id, item_version)
);
CREATE TABLE IF NOT EXISTS memory_store_versions (
    store_version INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_membership (
    store_version INTEGER NOT NULL REFERENCES memory_store_versions (store_version),
    item_id TEXT NOT NULL,
    item_version INTEGER NOT NULL,
    PRIMARY KEY (store_version, item_id),
    FOREIGN KEY (item_id, item_version) REFERENCES memory_item_versions (item_id, item_version)
);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
    item_id UNINDEXED, item_version UNINDEXED, title, description, content
);
"""


class MemoryStore:
    """Read and write memory items by store version."""

    def __init__(self, path: Path) -> None:
        """Open (and create if needed) the store.

        Args:
            path: SQLite file; parent folders are created.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(path)
        self._con.execute("PRAGMA foreign_keys = ON")
        self._con.executescript(_SCHEMA)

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

    def current_version(self) -> int:
        """Return the latest store version.

        Returns:
            The version number, or 0 for an empty store.
        """
        row = self._con.execute("SELECT MAX(store_version) FROM memory_store_versions").fetchone()
        return int(row[0] or 0)

    def _resolve_version(self, version: int | None) -> int:
        """Return ``version`` (or the current one), checking that it exists."""
        resolved = self.current_version() if version is None else version
        if resolved < 0 or resolved > self.current_version():
            msg = f"Unknown store version: {resolved}"
            raise ValueError(msg)
        return resolved

    def _membership(self, version: int) -> dict[str, int]:
        """Return ``{item_id: item_version}`` for a store version."""
        rows = self._con.execute(
            "SELECT item_id, item_version FROM memory_membership WHERE store_version = ?",
            (version,),
        ).fetchall()
        return dict(rows)

    def _new_version(self, members: dict[str, int], reason: str) -> int:
        """Write a new store version with the given membership (inside a transaction)."""
        version = self.current_version() + 1
        self._con.execute(
            "INSERT INTO memory_store_versions VALUES (?, ?, ?)",
            (version, datetime.now(UTC).isoformat(timespec="seconds"), reason),
        )
        self._con.executemany(
            "INSERT INTO memory_membership VALUES (?, ?, ?)",
            [(version, item_id, item_version) for item_id, item_version in sorted(members.items())],
        )
        return version

    def apply(
        self,
        added_or_updated: Sequence[MemoryItem],
        removed_ids: Sequence[str],
        reason: str,
    ) -> int:
        """Create a new store version in one transaction.

        An item whose id is already in the store becomes a new item version.

        Args:
            added_or_updated: Items to add or replace.
            removed_ids: Ids to drop from the new version.
            reason: Why this version was created.

        Returns:
            The new store version.

        Raises:
            ValueError: If an id is repeated, is both added and removed, or a removed id is not in
                the current version. Nothing is written in that case.
        """
        ids = [item.id for item in added_or_updated]
        if len(ids) != len(set(ids)):
            msg = "the same item id appears twice in added_or_updated"
            raise ValueError(msg)
        members = self._membership(self.current_version())
        unknown = sorted(set(removed_ids) - set(members))
        if unknown:
            msg = f"cannot remove ids that are not in the current version: {unknown}"
            raise ValueError(msg)
        clash = sorted(set(ids) & set(removed_ids))
        if clash:
            msg = f"ids both added and removed: {clash}"
            raise ValueError(msg)

        with self._con:
            for item_id in removed_ids:
                del members[item_id]
            for item in added_or_updated:
                latest = self._con.execute(
                    "SELECT MAX(item_version) FROM memory_item_versions WHERE item_id = ?",
                    (item.id,),
                ).fetchone()[0]
                item_version = (latest or 0) + 1
                self._con.execute(
                    "INSERT INTO memory_item_versions VALUES (?, ?, ?)",
                    (item.id, item_version, item.model_dump_json()),
                )
                self._con.execute(
                    "INSERT INTO memory_fts (item_id, item_version, title, description, content) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (item.id, item_version, item.title, item.description, item.content),
                )
                members[item.id] = item_version
            return self._new_version(members, reason)

    def item_versions(self, version: int | None = None) -> dict[str, int]:
        """Return which item version is active for each item id.

        Args:
            version: Store version; defaults to the current one.

        Returns:
            ``{item_id: item_version}``.

        Raises:
            ValueError: If the store version does not exist.
        """
        return self._membership(self._resolve_version(version))

    def list_items(self, version: int | None = None) -> list[MemoryItem]:
        """List the items active in a store version.

        Args:
            version: Store version; defaults to the current one.

        Returns:
            Items ordered by id.

        Raises:
            ValueError: If the store version does not exist.
        """
        resolved = self._resolve_version(version)
        rows = self._con.execute(
            "SELECT v.payload FROM memory_membership m JOIN memory_item_versions v "
            "ON v.item_id = m.item_id AND v.item_version = m.item_version "
            "WHERE m.store_version = ? ORDER BY m.item_id",
            (resolved,),
        ).fetchall()
        return [MemoryItem.model_validate_json(row[0]) for row in rows]

    def rollback(self, to_version: int, reason: str) -> int:
        """Restore an earlier version by creating a new one with the same membership.

        Args:
            to_version: Store version to copy; 0 restores the empty store.
            reason: Why the rollback happened.

        Returns:
            The new store version.

        Raises:
            ValueError: If ``to_version`` does not exist.
        """
        members = self._membership(self._resolve_version(to_version))
        with self._con:
            return self._new_version(members, reason)

    def search(self, query: str, top_k: int) -> list[MemoryItem]:
        """Find items in the current version by keyword, best match first.

        The query is reduced to its word tokens, each quoted and joined with OR, so user text
        cannot break FTS5 syntax.

        Args:
            query: Free text.
            top_k: Maximum number of items.

        Returns:
            Matching items ranked by BM25 over title, description and content. Empty if the query
            has no word tokens.
        """
        tokens = _TOKEN.findall(query)
        if not tokens or top_k <= 0:
            return []
        match = " OR ".join(f'"{token}"' for token in tokens)
        rows = self._con.execute(
            "SELECT v.payload FROM memory_fts "
            "JOIN memory_membership m ON m.item_id = memory_fts.item_id "
            "AND m.item_version = memory_fts.item_version AND m.store_version = ? "
            "JOIN memory_item_versions v ON v.item_id = m.item_id "
            "AND v.item_version = m.item_version "
            "WHERE memory_fts MATCH ? ORDER BY bm25(memory_fts), m.item_id LIMIT ?",
            (self.current_version(), match, top_k),
        ).fetchall()
        return [MemoryItem.model_validate_json(row[0]) for row in rows]
