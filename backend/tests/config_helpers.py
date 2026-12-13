"""Shared helpers to write and load catalog configuration in tests."""

from pathlib import Path

from app.catalog_config import CatalogConfig, load_catalog_config
from app.sources.registry import SourceTypeRegistry, default_registry
from tests.fakes import FakeSource, FakeSourceType


def registry() -> SourceTypeRegistry:
    """
    Build a registry with the fake type plus the pending Phase 1 types.

    :returns: The registry.
    """
    result = default_registry()
    result.register("fake", FakeSourceType({"w": FakeSource()}))
    return result


def load(
    tmp_path: Path,
    text: str,
    env: dict[str, str] | None = None,
    reg: SourceTypeRegistry | None = None,
) -> CatalogConfig:
    """
    Write and load a configuration file.

    :param tmp_path: Temporary directory.
    :param text: YAML text.
    :param env: Environment mapping.
    :param reg: Source type registry; default: :func:`registry`.
    :returns: The configuration.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return load_catalog_config(path, env=env or {}, registry=reg or registry())
