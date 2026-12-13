"""
The ``unknown_namespace`` issue at the published level.

A record of the public namespace P links to a namespace that is not
configured. The issue says that no such namespace exists, so it goes
only to a caller who reads every configured namespace fully (the
admin). A caller at the published level never gets it, even when every
configured namespace is public: whether it appears would otherwise tell
them whether a namespace they cannot read exists. Each test runs with
P the only public namespace, and with A and B public as well.
"""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    OPEN_NAMESPACE,
    OPEN_SOURCE,
    P,
    public_catalog,
)
from tests.routers.access.support import ACCESS, A, B
from tests.routers.approval.support import (
    CatalogExtra,
    as_user,
    catalog_yaml,
)
from tests.routers.conftest import adr, get_detail, seed

P_LINKS_NOWHERE = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000c1")
GONE = uuid.UUID("c0c0c0c0-0000-4000-8000-0000000000ff")

#: The grants of A and B, with both namespaces public too.
PUBLIC_GRANTS = {
    A: "{public: true, read: [reader-a], operate: [operator-a]}",
    B: "{public: true, read: [reader-b]}",
}


def _every_namespace_public(root: Path) -> str:
    """
    Render the catalog of P, A and B with every namespace public.

    :param root: Filesystem root shared by the registrations.
    :returns: The YAML text.
    """
    return catalog_yaml(
        root,
        access=ACCESS,
        namespace_access=PUBLIC_GRANTS,
        extra=CatalogExtra(
            second="global",
            namespaces=OPEN_NAMESPACE.format(public="true"),
            sources=OPEN_SOURCE.format(root=root),
        ),
    )


@pytest.fixture(params=[False, True], ids=["p-public", "every-public"])
def catalog_file(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """
    Write the catalog with P public, and maybe A and B as well.

    :param tmp_path: Pytest temporary directory.
    :param request: Whether every namespace is public.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    path = tmp_path / "catalog.yaml"
    render = _every_namespace_public if request.param else public_catalog
    path.write_text(render(root), encoding="utf-8")
    return path


@pytest.fixture
def links_nowhere(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Publish a record of P that updates a record of no namespace.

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
    detail = get_detail(client, P_LINKS_NOWHERE, namespace=P)
    return [issue["code"] for issue in detail["issues"]]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_never_learns_of_an_unknown_namespace(
    links_nowhere: TestClient, who: str
) -> None:
    """Ensure no caller at the published level gets the issue."""
    if who != "anonymous":
        as_user(links_nowhere, sub=who, roles=(who,))

    assert _issue_codes(links_nowhere) == []


def test_full_reader_of_every_namespace_gets_the_issue(
    links_nowhere: TestClient,
) -> None:
    """Ensure a reader of every namespace learns it is unknown (control)."""
    as_user(links_nowhere, sub="admin", roles=("admin",))

    assert _issue_codes(links_nowhere) == ["unknown_namespace"]
