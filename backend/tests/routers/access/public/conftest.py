"""
Fixtures of the public namespace tests.

Overrides the access tests' ``catalog_file`` with the public namespace
P next to A and B, and stores P's rows (see
:mod:`tests.routers.access.public.support`).
"""

import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.approval import DecisionAction
from app.domain.identity import AdrId
from app.domain.issues import IssueCode, error
from app.domain.visibility import Visibility
from app.storage.port import (
    CatalogStore,
    IntakeKind,
    NewDecision,
    NotIndexedWrite,
    PollStatus,
    RecordState,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    OPEN_NAMESPACE,
    OPEN_SOURCE,
    P_ACTOR_DISPLAY,
    P_ACTOR_EMAIL,
    P_ACTOR_ISSUER,
    P_ACTOR_SUBJECT,
    P_COMMENT,
    P_DRAFT,
    P_ENTRY,
    P_HIDDEN,
    P_PROVENANCE,
    P_PUB,
    P_TITLE,
    P,
)
from tests.routers.access.support import ACCESS, GRANTS
from tests.routers.approval.support import as_user, catalog_yaml
from tests.routers.conftest import adr, seed


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the catalog of A and B plus the public namespace P.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    text = catalog_yaml(
        root, second="global", access=ACCESS, namespace_access=GRANTS
    )
    assert text.count("\nsources:\n") == 1
    assert text.count("\napproval_policies:") == 1
    text = text.replace("\nsources:\n", f"{OPEN_NAMESPACE}\nsources:\n")
    text = text.replace(
        "\napproval_policies:",
        OPEN_SOURCE.format(root=root) + "\napproval_policies:",
    )
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _accept_published(store: CatalogStore) -> None:
    """
    Accept P's published record, with canaries for who and why.

    :param store: Store of ``opensrc``'s locked unit of work.
    """
    published = store.get_published(
        AdrId(P, P_PUB), visibility=Visibility.internal([P])
    )
    assert published is not None
    store.append_decision(
        NewDecision(
            namespace=P,
            adr_uuid=P_PUB,
            digest=published.digest,
            action=DecisionAction.ACCEPTED,
            actor_issuer=P_ACTOR_ISSUER,
            actor_subject=P_ACTOR_SUBJECT,
            actor_display=P_ACTOR_DISPLAY,
            actor_email=P_ACTOR_EMAIL,
            comment=P_COMMENT,
            policy_id="global",
            policy_version=3,
            provenance={"kind": "published", "ref": P_PROVENANCE},
        )
    )


def _seed_open(provider: PostgresStoreProvider) -> None:
    """
    Store P's published record, its hidden rows, entry and poll error.

    :param provider: Store provider.
    """
    with provider.lock_registration("opensrc") as store:
        seed(store, source_id="opensrc", content=adr(P_PUB, title=P_TITLE))
        _accept_published(store)
        seed(
            store,
            source_id="opensrc",
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(P_PUB, title=f"{P_HIDDEN} candidate"),
        )
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/draft.md",
            ref="draft",
            kind=RecordState.CANDIDATE,
            content=adr(P_DRAFT, title=f"{P_HIDDEN} draft"),
        )
    with provider.unit_of_work() as store:
        store.put_not_indexed(
            NotIndexedWrite(
                key=P_ENTRY,
                namespace=P,
                origin=IntakeKind.POLL,
                reasons=(error(IssueCode.DUPLICATE_UUID, P_ENTRY.path),),
                holder_uuid=P_PUB,
            )
        )
        store.update_poll_status(
            "opensrc",
            PollStatus.FAILED,
            datetime.datetime.now(datetime.UTC),
            {"message": f"{P_HIDDEN} opensrc is broken"},
        )


@pytest.fixture
def anonymous(
    seeded: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Store the rows of A, B and P, then drop the session cookie.

    :param seeded: Client with A's and B's rows stored.
    :param provider: Store provider.
    :returns: The client, without a session.
    """
    _seed_open(provider)
    seeded.cookies.clear()
    return seeded


@pytest.fixture
def nobody(anonymous: TestClient) -> TestClient:
    """
    Sign in without any grant.

    :param anonymous: Client with every row stored.
    :returns: The client, as ``nobody``.
    """
    as_user(anonymous, sub="nobody", roles=("nobody",))
    return anonymous
