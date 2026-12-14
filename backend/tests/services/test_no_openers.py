"""Tests for a registry built without adapter openers."""

from pathlib import Path

import pytest

from app.catalog_config import load_catalog_config
from app.composition import load_catalog
from app.config import Settings
from app.runner_composition import load_runner_catalog
from app.services.polling import PollingService
from app.services.registrations import sync_namespace
from app.sources.registry import default_registry
from app.storage.port import PollStatus
from app.storage.postgres.store import PostgresStoreProvider

EXAMPLE = Path(__file__).resolve().parents[3] / "catalog.example.yaml"


def test_bindings_without_openers_keep_scope_secrets_and_pollable() -> None:
    """Ensure only the opener is stripped from every binding."""
    with_openers = load_catalog_config(
        EXAMPLE, env={}, registry=default_registry()
    )
    without = load_catalog_config(
        EXAMPLE, env={}, registry=default_registry(openers=False)
    )

    assert [s.id for s in without.sources] == [
        s.id for s in with_openers.sources
    ]
    for plain, stripped in zip(
        with_openers.sources, without.sources, strict=True
    ):
        assert plain.binding is not None
        assert stripped.binding is not None
        assert plain.binding.open_adapter is not None
        assert stripped.binding.open_adapter is None
        assert stripped.binding.required_env == plain.binding.required_env
        assert stripped.pollable is plain.pollable
        assert stripped.pollable
    gitlab = without.sources[1]
    assert gitlab.binding is not None
    assert gitlab.binding.required_env == ("ADRIANO_GITLAB_TOKEN_PLATFORM",)
    assert gitlab.binding.in_scope("shop/gateway")
    assert not gitlab.binding.in_scope("shop/ledger")


def test_load_catalog_openers_flag(test_settings: Settings) -> None:
    """Ensure load_catalog passes the flag down to the registry."""
    settings = test_settings.model_copy(update={"config_file": str(EXAMPLE)})

    default = load_catalog(settings)
    stripped = load_catalog(settings, openers=False)

    assert all(s.binding and s.binding.open_adapter for s in default.sources)
    assert all(
        s.binding and not s.binding.open_adapter for s in stripped.sources
    )
    assert [s.pollable for s in stripped.sources] == [
        s.pollable for s in default.sources
    ]


def test_runner_catalog_holds_its_openers_only_and_no_push_token(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure a runner holds no push token, no other namespace's opener."""
    for name in (
        "ADRIANO_PUSH_TOKEN_CENTRAL",
        "ADRIANO_PUSH_TOKEN_PLATFORM",
        "ADRIANO_PUSH_TOKEN_PAYMENTS",
        "ADRIANO_GITLAB_TOKEN_PAYMENTS",
    ):
        monkeypatch.setenv(name, f"{name}-value")
    settings = test_settings.model_copy(update={"config_file": str(EXAMPLE)})
    assert all(s.push_tokens for s in load_catalog(settings).sources)

    config = load_runner_catalog(settings, "platform")

    openers = {
        s.id: s.binding is not None and s.binding.open_adapter is not None
        for s in config.sources
    }
    assert openers == {
        "central": True,
        "gitlab-platform": True,
        "gitlab-payments": False,
    }
    assert [s.push_tokens for s in config.sources] == [(), (), ()]
    assert all(s.pollable for s in config.sources)


async def test_collection_refuses_a_binding_without_an_opener(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure polling a stripped binding fails with a plain source error."""
    config = load_catalog_config(
        EXAMPLE, env={}, registry=default_registry(openers=False)
    )
    scope = sync_namespace(provider, config, "platform")
    polling = PollingService(provider, scope, concurrency=2)

    # Not "central": the provider fixture stores that id in another
    # namespace, so the synced scope rightly leaves it out.
    outcome = await polling.poll_source("gitlab-platform")

    assert outcome.status is PollStatus.FAILED
    assert [p.code for p in outcome.problems] == ["source_error"]
    assert "holds no source openers" in outcome.problems[0].message
