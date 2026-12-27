"""
The ``unknown_space`` issue at the published level.

A record of the public space P links to a space that is not
configured. The issue says that no such space exists, so it goes
only to a caller who reads every configured space fully (the
admin). A caller at the published level never gets it, even when every
configured space is public: whether it appears would otherwise tell
them whether a space they cannot read exists. Each test runs with
P the only public space, and with A and B public as well.
"""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import P, public_catalog
from tests.routers.access.support import GRANTS, A, B
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, get_detail, seed

P_LINKS_NOWHERE = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000c1")
GONE = uuid.UUID("c0c0c0c0-0000-4000-8000-0000000000ff")

#: The grants of A and B, with both spaces public too.
PUBLIC_GRANTS = {
    A: "{public: true, read: [reader-a], operate: [operator-a]}",
    B: "{public: true, read: [reader-b]}",
}


@pytest.fixture(params=[False, True], ids=["p-public", "every-public"])
def catalog_file(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """
    Write the catalog with P public, and maybe A and B as well.

    :param tmp_path: Pytest temporary directory.
    :param request: Whether every space is public.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    path = tmp_path / "catalog.yaml"
    grants = PUBLIC_GRANTS if request.param else GRANTS
    path.write_text(public_catalog(root, grants=grants), encoding="utf-8")
    return path


@pytest.fixture
def links_nowhere(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Publish a record of P that updates a record of no space.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/nowhere.md",
            content=adr(
                P_LINKS_NOWHERE,
                title="Links nowhere",
                extra=f"updates: [nowhere:{GONE}]\n",
            ),
        )
    return anonymous


def _issue_codes(client: TestClient) -> list[str]:
    """
    List the read-time issues of the record that links nowhere.

    :param client: Test client.
    :returns: Their codes.
    """
    detail = get_detail(client, P_LINKS_NOWHERE, space=P)
    return [issue["code"] for issue in detail["issues"]]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_never_learns_of_an_unknown_space(
    links_nowhere: TestClient, who: str
) -> None:
    """Ensure no caller at the published level gets the issue."""
    if who != "anonymous":
        as_user(links_nowhere, sub=who, roles=(who,))

    assert _issue_codes(links_nowhere) == []


def test_full_reader_of_every_space_gets_the_issue(
    links_nowhere: TestClient,
) -> None:
    """Ensure a reader of every space learns it is unknown (control)."""
    as_user(links_nowhere, sub="admin", roles=("admin",))

    assert _issue_codes(links_nowhere) == ["unknown_space"]
