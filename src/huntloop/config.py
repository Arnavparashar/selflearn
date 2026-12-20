"""Typed configuration loaded from ``config/default.yaml``.

Covers the PRD "Config" row of the technical stack: one YAML file holds the step limit, k, N, M,
budgets, model ids and paths. Unknown keys fail loudly so typos are caught at load time.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.yaml"


class ConfigError(Exception):
    """Raised when the configuration file is missing or invalid."""


class _Strict(BaseModel):
    """Base model that rejects unknown keys."""

    model_config = ConfigDict(extra="forbid")


class PathsConfig(_Strict):
    """Filesystem locations. Relative values resolve against the project root."""

    raw_dir: Path
    db_dir: Path
    tasks_file: Path
    splits_file: Path
    store_path: Path


class AgentConfig(_Strict):
    """Agent runtime limits."""

    max_steps: int
    max_result_rows: int
    query_timeout_s: float
    retrieval_top_k: int
    memory_token_budget: int
    temperature: float = 0.0
    max_reply_tokens: int = 1024
    max_observation_chars: int = 1500


class ImproveConfig(_Strict):
    """Improvement loop settings."""

    reference_attempts: int
    min_cluster_size: int
    decay_after_tasks: int


class GatesConfig(_Strict):
    """Gate 1 thresholds."""

    max_item_chars: int
    near_duplicate_jaccard: float
    gold_sql_ngram: int


class ModelConfig(_Strict):
    """One OpenAI-compatible chat endpoint."""

    base_url: str
    model: str
    api_key_env: str | None
    timeout_s: float
    seed: int | None = None
    context_tokens: int | None = None
    thinking_control: Literal["none", "ollama"] = "none"


class ModelsConfig(_Strict):
    """The two model roles."""

    actor: ModelConfig
    reflector: ModelConfig


class Config(_Strict):
    """Top-level configuration."""

    paths: PathsConfig
    datasets_manifest: Path
    download_timeout_s: float
    agent: AgentConfig
    improve: ImproveConfig
    gates: GatesConfig
    models: ModelsConfig


def _resolve(path: Path) -> Path:
    """Resolve a possibly relative path against the project root.

    Args:
        path: Absolute or project-relative path.

    Returns:
        An absolute path.
    """
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_config(path: Path | None = None) -> Config:
    """Load and validate a configuration file.

    Args:
        path: Config file to read. Defaults to ``config/default.yaml`` in the project root.

    Returns:
        The validated configuration with all paths made absolute.

    Raises:
        ConfigError: If the file is missing, is not valid YAML, or fails validation.
    """
    config_path = path if path is not None else DEFAULT_CONFIG_PATH
    if not config_path.is_file():
        msg = f"Config file not found: {config_path}"
        raise ConfigError(msg)
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config = Config.model_validate(data)
    except (yaml.YAMLError, ValueError) as exc:
        msg = f"Invalid config {config_path}: {exc}"
        raise ConfigError(msg) from exc

    resolved_paths = PathsConfig(
        **{name: _resolve(value) for name, value in config.paths.model_dump().items()}
    )
    return config.model_copy(
        update={
            "paths": resolved_paths,
            "datasets_manifest": _resolve(config.datasets_manifest),
        }
    )
