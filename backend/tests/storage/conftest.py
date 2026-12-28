"""
Fixtures for the PostgreSQL storage integration tests.

The schema is built once per test session on the test database
(``ADRIANO_TEST_DATABASE_URL``) by running the real Alembic migrations
on an emptied database. Every test starts from truncated tables and the
sources ``central`` and ``other`` in space ``test``; the
:func:`second_space` fixture adds ``remote`` in space
``second``.
"""

import dataclasses
import datetime
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TypedDict, Unpack

import pytest
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import _make_engine_url
from app.domain.approval import DecisionAction
from app.domain.hashing import content_digest
from app.domain.identity import AdrId
from app.domain.issues import Issue
from app.domain.values import Links, RecordKind, TitleSource
from app.domain.visibility import Visibility
from app.storage.port import (
    CatalogStore,
    JsonObject,
    NewDecision,
    RecordWrite,
)
from app.storage.postgres.migrations import upgrade_to_head
from app.storage.postgres.store import PostgresStoreProvider
from tests.conftest import TEST_DATABASE_URL
from tests.support.catalog import (
    LIBRARY_TABLES,
    SpaceSpec,
    add_spaces,
)
from tests.support.catalog import source_id as id_of

BACKEND_DIR = Path(__file__).resolve().parents[2]
TABLES = (
    "decision_event, record, not_indexed, revision, push_token, "
    "push_delivery, space_settings, turnstile_agent_token, "
    "turnstile_browser_session, turnstile_started_sign_in, "
    "turnstile_account, " + ", ".join(LIBRARY_TABLES)
)
SOURCES = ("central", "other")

#: Space of every test source (``remote`` exists only with
#: the :func:`second_space` fixture). Records follow their
#: source's space, as in intake.
SPACES = {
    "central": "test",
    "other": "test",
    "remote": "second",
    "opensrc": "open",
}

#: Sees every space the tests store rows in. Storage tests that are
#: not about access read with it; the deny paths are in
#: ``test_visibility.py``.
EVERYTHING = Visibility.internal(set(SPACES.values()))

#: The migration's TRUNCATE guard on ``decision_event``.
_TRUNCATE_GUARD = "decision_event_no_truncate"


def truncate_all(connection: Connection) -> None:
    """
    Empty every table, bypassing the decision_event TRUNCATE guard.

    Test-only. The guard is disabled and re-enabled inside the
    caller's transaction: ``ALTER TABLE`` takes an exclusive lock and is
    transactional, so no other session ever sees it disabled. The test
    role owns the tables, which is all ``DISABLE TRIGGER`` needs.

    :param connection: A connection inside an open transaction.
    """
    guard = f"ALTER TABLE decision_event {{}} TRIGGER {_TRUNCATE_GUARD}"
    connection.execute(text(guard.format("DISABLE")))
    connection.execute(text(f"TRUNCATE {TABLES}"))
    connection.execute(text(guard.format("ENABLE")))


def database_url_for_tests() -> str:
    """
    Read the plain test DSN from the settings.

    :returns: ``ADRIANO_TEST_DATABASE_URL``.
    """
    return TEST_DATABASE_URL


def make_engine() -> Engine:
    """
    Create a fresh engine for the test database.

    :returns: The engine.
    """
    return create_engine(_make_engine_url(database_url_for_tests()))


def empty_database(engine: Engine) -> None:
    """
    Drop everything in the test database, whatever version made it.

    :param engine: Engine bound to the test database.
    """
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


def alembic_config() -> Config:
    """
    Build an Alembic config bound to the test database.

    :returns: The config (logging left untouched).
    """
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url_for_tests()
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    """
    Migrate the test database from scratch once per session.

    :returns: An engine bound to the migrated test database.
    """
    engine = make_engine()
    empty_database(engine)
    upgrade_to_head(database_url_for_tests())
    yield engine
    engine.dispose()


@pytest.fixture
def engine(migrated_engine: Engine) -> Engine:
    """
    Provide the engine with empty tables and the sources of ``test``.

    :param migrated_engine: Session-wide migrated engine.
    :returns: The same engine.
    """
    with migrated_engine.begin() as connection:
        truncate_all(connection)
    add_spaces(migrated_engine, SpaceSpec(slug="test", sources=SOURCES))
    return migrated_engine


@pytest.fixture
def second_space(engine: Engine) -> str:
    """
    Add the source ``remote`` in a second space.

    :param engine: Clean engine with ``central`` and ``other``.
    :returns: The second space's id (``second``).
    """
    add_spaces(engine, SpaceSpec(slug="second", sources=("remote",)))
    return SPACES["remote"]


@pytest.fixture
def impatient(engine: Engine) -> Iterator[PostgresStoreProvider]:
    """
    Build a second provider whose lock waits time out after 200 ms.

    :param engine: Clean engine (ensures the schema exists).
    :returns: A provider on a separate engine.
    """
    other = create_engine(
        _make_engine_url(database_url_for_tests()),
        connect_args={"options": "-c lock_timeout=200"},
    )
    yield PostgresStoreProvider(sessionmaker(other))
    other.dispose()


@pytest.fixture
def provider(engine: Engine) -> PostgresStoreProvider:
    """
    Build a store provider over the clean test database.

    :param engine: Clean engine.
    :returns: The provider.
    """
    return PostgresStoreProvider(sessionmaker(engine))


def document(adr_uuid: uuid.UUID | None, title: str, body: str) -> str:
    """
    Render a small ADR document.

    :param adr_uuid: UUID written to the frontmatter, if any.
    :param title: Title written to the frontmatter.
    :param body: Markdown body.
    :returns: The document text.
    """
    uuid_line = "" if adr_uuid is None else f"uuid: {adr_uuid}\n"
    return f"---\n{uuid_line}title: {title}\n---\n{body}\n"


def put_record(
    store: CatalogStore,
    *,
    source_id: str = "central",
    project: str = "platform",
    path: str = "doc/decisions/2024-01-01-a.md",
    ref: str = "main",
    adr_uuid: uuid.UUID | None = None,
    title: str = "A decision",
    body: str = "Some body text.",
    change_token: str | None = "1:1",
    issues: tuple[Issue, ...] = (),
) -> RecordWrite:
    """
    Store the revision of a test document and build its record write.

    :param store: Store in the current unit of work.
    :param source_id: Name of the source; the record gets its space
        (:data:`SPACES`).
    :param project: Project path.
    :param path: File path.
    :param ref: Ref.
    :param adr_uuid: Authored UUID (``None``: a fresh random one).
    :param title: Title.
    :param body: Body text.
    :param change_token: Change token.
    :param issues: Validation issues.
    :returns: The record write (not yet upserted).
    """
    adr_uuid = adr_uuid or uuid.uuid4()
    content = document(adr_uuid, title, body)
    digest = str(content_digest(content.encode()))
    store.put_revision(digest, content)
    return RecordWrite(
        source_id=id_of(source_id),
        space=SPACES[source_id],
        project=project,
        path=path,
        ref=ref,
        adr_uuid=adr_uuid,
        digest=digest,
        change_token=change_token,
        metadata={"title": title},
        title=title,
        title_source=TitleSource.FRONTMATTER,
        decision_date=datetime.date(2024, 1, 1),
        decision_date_inferred=False,
        record_kind=RecordKind.DECISION,
        draft=False,
        links=Links(),
        rendered_html=f"<p>{body}</p>",
        issues=issues,
    )


class DecisionOverrides(TypedDict, total=False):
    """
    Fields of :func:`new_decision` a test may set instead of the defaults.

    Who decided and why, e.g. canaries that
    must not reach a caller who sees the decision redacted.
    """

    actor_id: str
    actor_display: str | None
    actor_email: str | None
    comment: str | None
    provenance: JsonObject


def new_decision(
    adr: AdrId,
    digest: str,
    action: DecisionAction = DecisionAction.ACCEPTED,
    **overrides: Unpack[DecisionOverrides],
) -> NewDecision:
    """
    Build a decision by ``reviewer-1``.

    :param adr: Decided ADR.
    :param digest: Decided digest.
    :param action: Accepted or rejected.
    :param overrides: Reviewer, comment and provenance
        to use instead of the defaults.
    :returns: The decision.
    """
    decision = NewDecision(
        space=adr.space,
        adr_uuid=adr.uuid,
        digest=digest,
        action=action,
        actor_id="reviewer-1",
        actor_display=None,
        actor_email=None,
        comment=None,
    )
    return dataclasses.replace(decision, **overrides)


def accepted_decision(write: RecordWrite) -> NewDecision:
    """
    Build an acceptance of a record write's digest in its space.

    :param write: The record write.
    :returns: The decision.
    """
    return new_decision(AdrId(write.space, write.adr_uuid), write.digest)
