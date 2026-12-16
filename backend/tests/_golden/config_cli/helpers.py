"""Shared helpers of the config/CLI golden tests (no database)."""

from pathlib import Path

from app.catalog_config import CatalogConfig, load_catalog_config
from app.sources.registry import default_registry


def load(
    tmp_path: Path, text: str, env: dict[str, str] | None = None
) -> CatalogConfig:
    """
    Write and load a catalog file with the default source registry.

    :param tmp_path: Temporary directory.
    :param text: YAML text.
    :param env: Environment mapping.
    :returns: The loaded configuration.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return load_catalog_config(path, env=env or {}, registry=default_registry())


def findings(config: CatalogConfig) -> list[tuple[str, str, str]]:
    """
    List problems as (severity, location, message), in found order.

    :param config: Loaded configuration.
    :returns: The findings.
    """
    return [(p.severity.value, p.location, p.message) for p in config.problems]
