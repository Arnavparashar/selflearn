"""Tests for huntloop.config."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from huntloop.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT, ConfigError, load_config


def test_loads_default() -> None:
    cfg = load_config()
    assert cfg.agent.max_steps == 15
    assert cfg.download_timeout_s == 60
    assert cfg.models.actor.api_key_env is None
    assert cfg.models.reflector.api_key_env == "NVIDIA_API_KEY"


def test_relative_paths_resolve_to_project_root(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg = load_config()
    assert cfg.paths.raw_dir == PROJECT_ROOT / "data" / "raw"
    assert cfg.paths.tasks_file == PROJECT_ROOT / "tasks" / "tasks.jsonl"
    assert cfg.datasets_manifest == PROJECT_ROOT / "config" / "datasets.yaml"


def test_absolute_paths_are_kept(tmp_config: Path) -> None:
    cfg = load_config(tmp_config)
    assert cfg.paths.raw_dir == tmp_config.parent / "raw"


def test_unknown_key_fails(tmp_path: Path) -> None:
    data = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    data["agent"]["max_stepz"] = 3
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="max_stepz"):
        load_config(bad)


def test_missing_file_gives_clear_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")


def test_invalid_yaml_gives_clear_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("paths: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid config"):
        load_config(bad)
