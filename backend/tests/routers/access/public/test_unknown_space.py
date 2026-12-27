"""
The ``unknown_space`` issue at the published level.

A record of the public space P links to a space that does not exist. The
issue says so, so it goes only to a caller who reads every space fully
(the manager). A caller at the published level never gets it, even when every
space is public: whether it appears would otherwise tell
them whether a space they cannot read exists. Each test runs with
P the only public space, and with A and B public as well.
"""

import dataclasses
import uuid

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import SPACE_P, P
from tests.routers.access.support import SPACE_A, SPACE_B
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, get_detail, seed
from tests.support.catalog import SpaceSpec

P_LINKS_NOWHERE = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000c1")
GONE = uuid.UUID("c0c0c0c0-0000-4000-8000-0000000000ff")


@pytest.fixture(params=["members", "public"], ids=["p-public", "every-public"])
def spaces(request: pytest.FixtureRequest) -> tuple[SpaceSpec, ...]:
    """
    Name the public space P, and A and B, maybe public as well.

    :param request: The visibility of A and B.
    :returns: The spaces.
    """
    others = (
        dataclasses.replace(space, visibility=request.param)
        for space in (SPACE_A, SPACE_B)
    )
    return (*others, SPACE_P)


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
    with provider.unit_of_work() as store:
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
    as_user(links_nowhere, sub="manager", roles=("manager",))

    assert _issue_codes(links_nowhere) == ["unknown_space"]
