"""Tests for the owners of configuration problems and their filter."""

import logging
from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig
from app.composition import log_problems
from tests.config_helpers import load

CATALOG = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [admin]}}]
namespaces:
  - {id: alpha, title: Alpha, approval_policy: global}
  - {id: beta, title: Beta, approval_policy: missing}
  - id: gamma
    title: Gamma
    approval_policy: global
    access: {operate: ['adriano:signed-in']}
sources:
  - id: one
    namespace: alpha
    type: filesystem
    root: ./root
    published_ref: local
    intake: [poll, push]
    push_tokens_env: [PUSH_UNSET]
  - id: two
    namespace: beta
    type: filesystem
    published_ref: local
  - {id: lost, namespace: nowhere, type: filesystem}
access: {read: [admin], operate: [admin]}
unknown: {}
"""


@pytest.fixture
def config(tmp_path: Path) -> CatalogConfig:
    """
    Load a catalog with findings of every kind of owner.

    :param tmp_path: Temporary directory.
    :returns: The configuration.
    """
    return load(tmp_path, CATALOG)


def test_problems_name_the_namespace_and_registration_they_concern(
    config: CatalogConfig,
) -> None:
    """Ensure each finding carries its owner, file-level ones none."""
    found = {p.location: (p.namespace, p.source_id) for p in config.problems}

    assert found == {
        "unknown": (None, None),
        "namespaces[1] (beta)": ("beta", None),
        "sources[0] (one)": ("alpha", "one"),
        "sources[1] (two)": ("beta", "two"),
        "sources[2]": (None, None),
        "namespaces[2] (gamma)": ("gamma", None),
        "namespaces[2] (gamma).access": ("gamma", None),
    }


def test_ingest_problems_keep_the_file_and_the_namespace(
    config: CatalogConfig,
) -> None:
    """Ensure a namespace sees the file's findings and its own only."""
    alpha = config.ingest_problems("alpha")
    beta = config.ingest_problems("beta")

    assert [(p.location, p.namespace) for p in alpha] == [
        ("unknown", None),
        ("sources[2]", None),
    ]
    assert [p.location for p in beta] == [
        "unknown",
        "namespaces[1] (beta)",
        "sources[1] (two)",
        "sources[2]",
    ]


def test_ingest_problems_leave_out_push_token_warnings(
    config: CatalogConfig,
) -> None:
    """Ensure no push-token warning reaches an ingest runner."""
    (one,) = [s for s in config.sources if s.id == "one"]

    messages = [p.message for p in config.ingest_problems("alpha")]

    assert len(one.warnings) == 2
    assert not set(one.warnings) & set(messages)


def test_log_problems_of_one_namespace(
    config: CatalogConfig, caplog: pytest.LogCaptureFixture
) -> None:
    """Ensure a namespace's process logs only its ingest findings."""
    with caplog.at_level(logging.WARNING):
        log_problems(config, "alpha")

    assert "unknown section" in caplog.text
    assert "beta" not in caplog.text
    assert "PUSH_UNSET" not in caplog.text
