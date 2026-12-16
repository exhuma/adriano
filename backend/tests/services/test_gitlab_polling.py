"""End-to-end polling tests for the GitLab adapter (real Postgres)."""

import datetime
import functools
import logging
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig, load_catalog_config
from app.services.polling import PollingService
from app.services.registrations import IngestScope, sync_registrations
from app.sources import gitlab
from app.sources.registry import SourceTypeRegistry, default_registry
from app.storage.port import ChangeTokenEntry, PollStatus
from app.storage.postgres.store import PostgresStoreProvider
from tests.gitlab_fake import BASE_URL, TOKEN, FakeGitLab, FakeRepo
from tests.storage.conftest import EVERYTHING

A = "doc/decisions/2024-01-01-a.md"
B = "doc/decisions/sub/2024-01-02-b.md"
C = "doc/decisions/2024-02-02-c.md"


def adr(title: str, adr_uuid: uuid.UUID | None = None) -> str:
    """
    Build a valid ADR document.

    :param title: Title.
    :param adr_uuid: Its UUID; default: a fresh one (a new ADR).
    :returns: The text.
    """
    adr_uuid = adr_uuid or uuid.uuid4()
    return f"---\nuuid: {adr_uuid}\ntitle: {title}\n---\nBody.\n"


async def no_sleep(_seconds: float) -> None:
    """
    Skip retry waits.

    :param _seconds: Requested wait.
    """


def registry(fake: FakeGitLab) -> SourceTypeRegistry:
    """
    Build a registry whose gitlab type talks to the fake.

    :param fake: Fake GitLab.
    :returns: The registry.
    """
    result = default_registry()
    result.register(
        "gitlab",
        functools.partial(
            gitlab.validate_settings,
            transport=fake.transport(),
            sleep=no_sleep,
        ),
    )
    return result


def make_config(
    tmp_path: Path,
    fake: FakeGitLab,
    scope: str = "{groups: [platform], include_subgroups: true}",
    env: dict[str, str] | None = None,
) -> CatalogConfig:
    """
    Load a one-registration ``gitlab`` configuration.

    :param tmp_path: Directory to write ``catalog.yaml`` into.
    :param fake: Fake GitLab.
    :param scope: The ``scope`` mapping, as YAML flow text.
    :param env: Environment of the registry (default: the token set).
    :returns: The configuration.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(
        "namespaces:\n  - id: test\n    title: Test\n"
        "sources:\n"
        "  - id: gl\n"
        "    namespace: test\n"
        "    type: gitlab\n"
        f"    base_url: {BASE_URL}\n"
        "    token_env: GL_TOKEN\n"
        f"    scope: {scope}\n"
        "    published_ref: '@project-default'\n",
        encoding="utf-8",
    )
    return load_catalog_config(
        path,
        env={"GL_TOKEN": TOKEN} if env is None else env,
        registry=registry(fake),
    )


def service(
    provider: PostgresStoreProvider, config: CatalogConfig
) -> PollingService:
    """
    Sync registrations and build the service.

    :param provider: Store provider.
    :param config: Configuration.
    :returns: The service.
    """
    effective = sync_registrations(provider, config)
    assert effective is not None
    scope = IngestScope.of(effective, "test")
    return PollingService(provider, scope, concurrency=2)


def tokens(
    provider: PostgresStoreProvider,
) -> dict[tuple[str, str], ChangeTokenEntry]:
    """
    Read stored published rows of the registration.

    :param provider: Store provider.
    :returns: Entries by ``(project, path)``.
    """
    with provider.unit_of_work() as store:
        entries = store.list_change_tokens("gl")
    return {(e.project, e.path): e for e in entries}


@pytest.fixture
def fake() -> FakeGitLab:
    """
    Build a fake with two projects (one in a subgroup) and three ADRs.

    :returns: The fake.
    """
    instance = FakeGitLab(page_size=2)
    api = instance.repo("platform/api")
    api.put(A, adr("A"))
    api.put(B, adr("B"))
    api.put("doc/decisions/README.md", "# not an ADR")
    instance.repo("platform/team/pay").put(C, adr("C"))
    instance.groups.add("platform")
    return instance


def repo(fake: FakeGitLab, path: str) -> FakeRepo:
    """
    Look up a fake repo.

    :param fake: Fake GitLab.
    :param path: Project path.
    :returns: The repo.
    """
    return fake.repos[path]


async def test_polls_ingest_then_skip_unchanged_branches(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a second poll of unchanged branches lists no tree."""
    polling = service(provider, make_config(tmp_path, fake))

    first = await polling.poll_source("gl")
    trees, blobs = fake.calls("tree"), fake.calls("blob")
    second = await polling.poll_source("gl")

    assert first.status is PollStatus.OK
    assert first.counts.created == 3
    assert set(tokens(provider)) == {
        ("platform/api", A),
        ("platform/api", B),
        ("platform/team/pay", C),
    }
    assert second.status is PollStatus.OK
    assert second.counts.unchanged == 3
    assert (fake.calls("tree"), fake.calls("blob")) == (trees, blobs)


async def test_moved_head_fetches_only_changed_blobs(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a new commit refetches only the file whose blob changed."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    blobs = fake.calls("blob")
    kept = tokens(provider)[("platform/api", B)].adr_uuid
    repo(fake, "platform/api").put(B, adr("B2", kept))

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.OK
    assert outcome.counts.updated == 1
    assert outcome.counts.tokens_refreshed == 1
    assert fake.calls("blob") == blobs + 1
    head = repo(fake, "platform/api").head
    assert head in (tokens(provider)[("platform/api", A)].change_token or "")


async def test_failed_new_file_is_retried_on_an_unchanged_head(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a new file whose fetch failed is fetched by the next poll."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    new = "doc/decisions/2024-03-03-new.md"
    repo(fake, "platform/api").put(new, adr("New"))
    fake.down.add("blob")

    failed = await polling.poll_source("gl")
    missing = ("platform/api", new) not in tokens(provider)
    fake.down.clear()
    retried = await polling.poll_source("gl")

    assert failed.status is PollStatus.PARTIAL
    assert missing
    assert retried.status is PollStatus.OK
    assert retried.counts.created == 1
    assert ("platform/api", new) in tokens(provider)


async def test_persistent_failure_is_partial_and_deletes_nothing(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a project that keeps failing keeps all of its records."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    before = tokens(provider)
    repo(fake, "platform/api").remove(B)
    fake.down.add("tree")

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.PARTIAL
    assert outcome.counts.deleted == 0
    assert "listing_failed" in {p.code for p in outcome.problems}
    assert tokens(provider) == before


async def test_failed_group_listing_deletes_nothing(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure an unreadable group listing preserves every record."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    before = tokens(provider)
    fake.down.add("groups")

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.PARTIAL
    assert tokens(provider) == before


EXPLICIT = "{groups: [platform], include_subgroups: true, projects: [ext/one]}"


@pytest.mark.parametrize(
    ("break_it", "code"),
    [
        (lambda fake: fake.repos.pop("ext/one"), "project_not_found"),
        (lambda fake: fake.down.add("project"), "project_unavailable"),
    ],
    ids=["deleted", "unavailable"],
)
async def test_lost_explicit_project_affects_only_itself(
    tmp_path: Path,
    provider: PostgresStoreProvider,
    fake: FakeGitLab,
    break_it: Callable[[FakeGitLab], object],
    code: str,
) -> None:
    """Ensure a lost explicit project keeps its records, others reconcile."""
    fake.repo("ext/one").put(A, adr("Ext"))
    polling = service(provider, make_config(tmp_path, fake, EXPLICIT))
    await polling.poll_source("gl")
    break_it(fake)
    repo(fake, "platform/api").remove(B)

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.PARTIAL
    assert [(p.code, p.project) for p in outcome.problems] == [
        (code, "ext/one")
    ]
    assert outcome.counts.deleted == 1
    assert set(tokens(provider)) == {
        ("ext/one", A),
        ("platform/api", A),
        ("platform/team/pay", C),
    }


async def test_archived_project_is_removed_on_a_complete_listing(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure archiving a project removes its records, and deletions."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    repo(fake, "platform/team/pay").archived = True
    repo(fake, "platform/api").remove(B)

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.OK
    assert outcome.counts.deleted == 2
    assert set(tokens(provider)) == {("platform/api", A)}


async def test_out_of_scope_projects_are_ignored(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure projects outside the scoped groups are never polled."""
    stray = fake.repo("elsewhere/shared")
    stray.put(A, adr("Stray"))
    fake.stray.append(stray)

    outcome = await service(provider, make_config(tmp_path, fake)).poll_source(
        "gl"
    )

    assert outcome.status is PollStatus.OK
    assert all(project != "elsewhere/shared" for project, _ in tokens(provider))
    assert not any(f"projects/{stray.id}/" in str(r.url) for r in fake.requests)


async def test_token_never_appears_in_logs_or_problems(
    tmp_path: Path,
    provider: PostgresStoreProvider,
    fake: FakeGitLab,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Ensure retries, failures and stored errors never expose the token."""
    caplog.set_level(logging.DEBUG)
    polling = service(provider, make_config(tmp_path, fake))
    fake.script["groups"] = [429, 500]
    fake.down.add("blob")

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.PARTIAL
    assert caplog.text
    assert TOKEN not in caplog.text
    assert TOKEN not in repr(outcome)
    with provider.unit_of_work() as store:
        row = store.get_registration("gl", visibility=EVERYTHING)
    assert row is not None
    assert TOKEN not in repr(row)


@pytest.mark.parametrize("env", [{}, {"GL_TOKEN": ""}])
async def test_missing_token_fails_the_poll_and_keeps_the_source_enabled(
    tmp_path: Path,
    provider: PostgresStoreProvider,
    fake: FakeGitLab,
    env: dict[str, str],
) -> None:
    """Ensure a missing token is a poll problem, not a config error."""
    config = make_config(tmp_path, fake, env=env)
    polling = service(provider, config)

    outcome = await polling.poll_source("gl")

    assert config.sources[0].enabled
    assert config.sources[0].pollable
    assert outcome.status is PollStatus.FAILED
    assert [p.code for p in outcome.problems] == ["token_env_missing"]
    assert "GL_TOKEN" in outcome.problems[0].message
    assert not fake.requests
    with provider.unit_of_work() as store:
        row = store.get_registration("gl", visibility=EVERYTHING)
    assert row is not None
    assert row.enabled
    assert row.last_status is PollStatus.FAILED


def first_seen(
    provider: PostgresStoreProvider, project: str, path: str
) -> datetime.datetime:
    """
    Read when a stored published row was first seen.

    :param provider: Store provider.
    :param project: Project path.
    :param path: File path.
    :returns: The row's ``first_seen_at``.
    """
    entry = tokens(provider)[(project, path)]
    with provider.unit_of_work() as store:
        record = store.get_published(entry.id, visibility=EVERYTHING)
    assert record is not None
    return record.first_seen_at


async def test_renamed_project_moves_its_records(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a rename inside a scoped group moves rows, deletes none."""
    polling = service(provider, make_config(tmp_path, fake))
    await polling.poll_source("gl")
    before = first_seen(provider, "platform/api", A)
    fake.rename("platform/api", "platform/core")

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.OK
    assert (outcome.counts.moved, outcome.counts.deleted) == (2, 0)
    assert set(tokens(provider)) == {
        ("platform/core", A),
        ("platform/core", B),
        ("platform/team/pay", C),
    }
    assert first_seen(provider, "platform/core", A) == before


async def test_renamed_explicit_project_is_moved_and_flagged(
    tmp_path: Path, provider: PostgresStoreProvider, fake: FakeGitLab
) -> None:
    """Ensure a redirected explicit project moves and asks for config."""
    fake.repo("ext/one").put(A, adr("Ext"))
    polling = service(provider, make_config(tmp_path, fake, EXPLICIT))
    await polling.poll_source("gl")
    before = first_seen(provider, "ext/one", A)
    fake.rename("ext/one", "ext/two")

    outcome = await polling.poll_source("gl")

    assert outcome.status is PollStatus.PARTIAL
    assert (outcome.counts.moved, outcome.counts.deleted) == (1, 0)
    assert ("project_renamed", "ext/one") in {
        (p.code, p.project) for p in outcome.problems
    }
    assert first_seen(provider, "ext/two", A) == before
