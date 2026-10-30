"""Shared test fixtures."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
import yaml

from huntloop.config import DEFAULT_CONFIG_PATH, Config, load_config


@pytest.fixture
def config() -> Config:
    """The repository default configuration."""
    return load_config()


@pytest.fixture
def tmp_config(tmp_path: Path) -> Path:
    """A config file whose paths all point inside ``tmp_path``.

    Returns:
        Path of the written config file.
    """
    data = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    data["paths"] = {
        "raw_dir": str(tmp_path / "raw"),
        "db_dir": str(tmp_path / "db"),
        "tasks_file": str(tmp_path / "tasks.jsonl"),
        "splits_file": str(tmp_path / "splits.json"),
        "store_path": str(tmp_path / "runs" / "store.sqlite"),
    }
    data["datasets_manifest"] = str(tmp_path / "datasets.yaml")
    out = tmp_path / "config.yaml"
    out.write_text(yaml.safe_dump(data), encoding="utf-8")
    return out


@pytest.fixture
def sample_db(tmp_path: Path) -> Path:
    """A small SQLite file with one table of five rows.

    Returns:
        Path of the database file.
    """
    path = tmp_path / "sample.sqlite"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, score REAL)")
    con.executemany(
        "INSERT INTO people VALUES (?, ?, ?)",
        [(1, "ann", 1.5), (2, "bob", 2.0), (3, "cy", None), (4, "di", 4.25), (5, "ed", 5.0)],
    )
    con.commit()
    con.close()
    return path
