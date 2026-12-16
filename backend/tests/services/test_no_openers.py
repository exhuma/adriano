"""
Tests for loading the catalog without openers or push tokens.

A registry built without adapter openers keeps the registrations
pollable; the runner's catalog holds only its namespace's openers and
no push token, and never reads one.
"""

import os
from collections.abc import Iterator, Mapping, MutableMapping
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

#: The push-token env vars of :data:`EXAMPLE`.
PUSH_TOKENS = (
    "ADRIANO_PUSH_TOKEN_CENTRAL",
    "ADRIANO_PUSH_TOKEN_PLATFORM",
    "ADRIANO_PUSH_TOKEN_PAYMENTS",
)


class RecordingEnviron(MutableMapping[str, str]):
    """
    An environment that records every name read from it.

    :param values: The variables.
    """

    def __init__(self, values: Mapping[str, str]) -> None:
        """
        Copy the variables.

        :param values: The variables.
        """
        self.values = dict(values)
        self.read: set[str] = set()

    def __getitem__(self, name: str) -> str:
        """
        Read a variable and record its name.

        :param name: Its name.
        :returns: Its value.
        """
        self.read.add(name)
        return self.values[name]

    def __setitem__(self, name: str, value: str) -> None:
        """
        Set a variable (pytest's own fixtures do).

        :param name: Its name.
        :param value: Its value.
        """
        self.values[name] = value

    def __delitem__(self, name: str) -> None:
        """
        Unset a variable.

        :param name: Its name.
        """
        del self.values[name]

    def __contains__(self, name: object) -> bool:
        """
        Tell whether a variable is set, recording its name.

        :param name: Its name.
        :returns: Whether it is set.
        """
        if isinstance(name, str):
            self.read.add(name)
        return name in self.values

    def __iter__(self) -> Iterator[str]:
        """
        Iterate the names; reading them all counts as reading each.

        :returns: The names.
        """
        self.read.update(self.values)
        return iter(self.values)

    def __len__(self) -> int:
        """
        Count the variables.

        :returns: How many are set.
        """
        return len(self.values)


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
    for name in (*PUSH_TOKENS, "ADRIANO_GITLAB_TOKEN_PAYMENTS"):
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


def test_runner_catalog_never_reads_a_push_token(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure no push-token env var is read, not only none returned."""
    environ = RecordingEnviron(
        {**os.environ, **{name: f"{name}-value" for name in PUSH_TOKENS}}
    )
    monkeypatch.setattr(os, "environ", environ)
    settings = test_settings.model_copy(update={"config_file": str(EXAMPLE)})
    load_catalog(settings)
    read_by_default = environ.read & set(PUSH_TOKENS)
    environ.read.clear()

    load_runner_catalog(settings, "platform")

    assert read_by_default == set(PUSH_TOKENS)
    assert environ.read & set(PUSH_TOKENS) == set()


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
