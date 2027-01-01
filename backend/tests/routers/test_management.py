"""
Tests of managing spaces, people, sources and push tokens over HTTP.

Who may call which route is tested in ``test_access_matrix.py``; these
tests follow what the calls do.
"""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Settings
from tests.auth_helpers import ClientFactory, client_factory, sign_in
from tests.routers.conftest import adr, record_path
from tests.support.catalog import source_id as id_of
from tests.support.runner import sync_files

ONE = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000001")
FILE = "adr/2024-01-01-a.md"
CENTRAL = f"/api/v1/spaces/test/sources/{id_of('central')}"
GITLAB = {
    "url": "https://git.example",
    "groups": [],
    "projects": ["platform"],
    "ref": "main",
    "path": "",
}


@pytest.fixture
def make_client(
    test_settings: Settings, clean_engine: Engine
) -> Iterator[ClientFactory]:
    """
    Build clients of apps with other settings.

    :param test_settings: Base test settings.
    :param clean_engine: The database with the spaces of the test.
    :returns: A factory ``(**settings_updates) -> client``.
    """
    with client_factory(test_settings) as factory:
        yield factory


def _create_space(client: TestClient, slug: str = "tools") -> None:
    """
    Create a space as the present user.

    :param client: Test client.
    :param slug: Its short name.
    """
    created = client.post(
        "/api/v1/spaces", json={"slug": slug, "name": slug.title()}
    )
    assert created.status_code == 201, created.text


def _permissions(client: TestClient, slug: str) -> list[str] | None:
    """
    Read what the present user may do in a space.

    :param client: Test client.
    :param slug: Its short name.
    :returns: The permissions; ``None`` if the user doesn't see it.
    """
    spaces = client.get("/api/v1/me").json()["spaces"]
    return {s["slug"]: s["permissions"] for s in spaces}.get(slug)


def _decide(client: TestClient, adr_uuid: uuid.UUID) -> None:
    """
    Approve a record as a reviewer, then be the manager again.

    :param client: Test client.
    :param adr_uuid: The ADR.
    """
    sign_in(client, roles=["adr-reviewer"])
    decided = client.post(
        f"{record_path(adr_uuid)}/decisions", json={"action": "accepted"}
    )
    assert decided.status_code == 201, decided.text
    sign_in(client, roles=["manager"])


def test_the_creator_of_a_space_manages_it(client: TestClient) -> None:
    """Ensure a new space is private and starts with the safe settings."""
    sign_in(client, sub="ada")
    _create_space(client)
    space = client.get("/api/v1/spaces/tools").json()
    sign_in(client, sub="bob")

    assert set(space["permissions"]) == {"manage", "read", "review"}
    assert (space["visibility"], space["approval_required"]) == (
        "members",
        True,
    )
    assert space["allow_self_approval"] is False
    assert client.get("/api/v1/spaces/tools").status_code == 404


def test_creating_spaces_can_be_limited_to_roles(
    make_client: ClientFactory,
) -> None:
    """Ensure only the configured roles create spaces."""
    client = make_client(space_creator_roles=frozenset({"architect"}))
    sign_in(client, roles=["developer"])
    refused = client.post("/api/v1/spaces", json={"slug": "a", "name": "A"})
    developer = client.get("/api/v1/me").json()
    sign_in(client, roles=["architect"])
    _create_space(client)

    assert (refused.status_code, refused.json()["code"]) == (403, "forbidden")
    assert developer["may_create_spaces"] is False
    assert client.get("/api/v1/me").json()["may_create_spaces"] is True


def test_the_operator_limits_the_spaces_of_a_person(
    make_client: ClientFactory,
) -> None:
    """Ensure the configured number counts, and the refusal says it."""
    client = make_client(spaces_per_person=1)
    sign_in(client, sub="ada")
    _create_space(client)
    refused = client.post("/api/v1/spaces", json={"slug": "b", "name": "B"})

    assert (refused.status_code, refused.json()["code"]) == (403, "forbidden")
    assert "1 space" in refused.json()["detail"]


@pytest.mark.parametrize(
    ("visibility", "signed_in", "anonymous"),
    [
        ("members", None, None),
        ("signed_in", ["read"], None),
        ("public", [], []),
    ],
)
def test_visibility_decides_who_else_sees_a_space(
    make_client: ClientFactory,
    visibility: str,
    signed_in: list[str] | None,
    anonymous: list[str] | None,
) -> None:
    """Ensure a changed visibility applies to people without permissions."""
    client = make_client(oidc_admin_roles=frozenset({"root"}))
    sign_in(client, roles=["manager", "root"])
    change = {
        "name": "Test",
        "description": "Ours",
        "accepts_shared_runners": True,
        "visibility": visibility,
        "approval_required": False,
        "allow_self_approval": True,
    }

    changed = client.put("/api/v1/spaces/test", json=change)

    assert changed.status_code == 200
    assert change.items() <= changed.json().items()
    sign_in(client, sub="stranger")
    assert _permissions(client, "test") == signed_in
    client.cookies.clear()
    assert _permissions(client, "test") == anonymous


def test_only_admins_open_a_space_to_others(make_client: ClientFactory) -> None:
    """Ensure a manager can change and close an open space, not open it."""
    client = make_client(oidc_admin_roles=frozenset({"root"}))

    def change(visibility: str, *roles: str, name: str = "Test") -> int:
        sign_in(client, roles=["manager", *roles])
        body = {
            "name": name,
            "description": "",
            "accepts_shared_runners": True,
            "visibility": visibility,
            "approval_required": True,
            "allow_self_approval": False,
        }
        return client.put("/api/v1/spaces/test", json=body).status_code

    assert [change("signed_in"), change("public")] == [403, 403]
    assert change("public", "root") == 200
    assert change("signed_in") == 403
    assert change("public", name="Renamed") == 200
    assert client.get("/api/v1/spaces/test").json()["name"] == "Renamed"
    assert [change("members"), change("public")] == [200, 403]


def test_an_invitation_makes_one_person_a_member(client: TestClient) -> None:
    """Ensure an invitation gives its permissions once, and can be undone."""
    invited = client.post(
        "/api/v1/spaces/test/invitations",
        json={"permissions": ["review"], "note": "for Ada"},
    ).json()
    token = {"token": invited["token"]}
    sign_in(client, sub="ada", name="Ada")
    seen = client.post("/api/v1/invitations/lookup", json=token)
    accepted = client.post("/api/v1/invitations/accept", json=token)
    as_member = _permissions(client, "test")
    sign_in(client, sub="bob")
    again = client.post("/api/v1/invitations/accept", json=token)
    sign_in(client, roles=["manager"])
    [member] = client.get("/api/v1/spaces/test/members").json()
    removed = client.delete(f"/api/v1/spaces/test/members/{member['user_id']}")
    sign_in(client, sub="ada", name="Ada")

    assert invited["path"] == f"/invitation#{invited['token']}"
    assert (seen.status_code, seen.json()["slug"]) == (200, "test")
    assert accepted.status_code == 200
    assert as_member == ["read", "review"]
    assert again.status_code == 404
    assert (member["display_name"], member["permissions"]) == (
        "Ada",
        ["review"],
    )
    assert removed.status_code == 204
    assert _permissions(client, "test") is None


def test_a_linked_role_gives_permissions(make_client: ClientFactory) -> None:
    """Ensure everybody with a role that an admin links gets in."""
    client = make_client(oidc_admin_roles=frozenset({"root"}))
    roles = "/api/v1/spaces/test/roles"
    sign_in(client, roles=["manager", "root"])
    client.put(roles, json={"role": "/team/a", "permissions": ["read"]})
    sign_in(client, sub="ada", roles=["/team/a"])
    linked = _permissions(client, "test")
    sign_in(client, roles=["manager", "root"])
    client.delete(roles, params={"role": "/team/a"})
    sign_in(client, sub="ada", roles=["/team/a"])

    assert linked == ["read"]
    assert _permissions(client, "test") is None


def test_an_admin_appoints_a_manager_and_sees_nothing(
    make_client: ClientFactory,
) -> None:
    """Ensure an admin can hand a space over without reading it."""
    client = make_client(oidc_admin_roles=frozenset({"root"}))
    sign_in(client, sub="ada")
    ada = client.get("/api/v1/me").json()["id"]
    sign_in(client, sub="root", roles=["root"])
    admin = client.get("/api/v1/me").json()
    appointed = client.post(
        "/api/v1/spaces/test/managers",
        json={"user_id": ada, "display_name": "Ada"},
    )
    sign_in(client, sub="ada")

    assert (admin["is_admin"], admin["spaces"]) == (True, [])
    assert appointed.status_code == 204
    assert "manage" in (_permissions(client, "test") or [])


def test_a_source_is_added_changed_and_ordered(client: TestClient) -> None:
    """Ensure managers configure sources, and never read tokens back."""
    sources = "/api/v1/spaces/test/sources"
    body = {
        "adapter": "gitlab",
        "name": "new",
        "settings": GITLAB,
        "credential": {"kind": "stored", "token": "glpat-secret"},
    }
    added = client.post(sources, json=body)
    new = added.json()["id"]
    order = [new, str(id_of("other")), str(id_of("central"))]
    client.put(f"{sources}/order", json={"order": order})
    changed = client.put(
        f"{sources}/{new}",
        json={
            "name": "renamed",
            "settings": GITLAB | {"ref": "stable"},
            "interval_seconds": 600,
        },
    )
    listed = client.get(sources)

    assert added.status_code == 201, added.text
    assert added.json()["last_status"] == "never"
    assert changed.json()["settings"]["ref"] == "stable"
    assert changed.json()["credential"] == {"kind": "stored", "name": None}
    assert [s["name"] for s in listed.json()] == ["renamed", "other", "central"]
    assert "glpat-secret" not in added.text + changed.text + listed.text


def test_a_source_with_wrong_settings_is_refused(client: TestClient) -> None:
    """Ensure wrong settings answer 422 in Adriano's error format."""
    refused = client.post(
        "/api/v1/spaces/test/sources",
        json={"adapter": "git", "name": "x", "settings": {"url": "nonsense"}},
    )

    assert refused.status_code == 422
    assert set(refused.json()) == {"detail", "code"}
    assert len(client.get("/api/v1/spaces/test/sources").json()) == 2


def _push(client: TestClient, token: str, project: str) -> int:
    """
    Push a candidate like a CI job.

    :param client: Test client.
    :param token: The push token.
    :param project: The project it belongs to.
    :returns: The status.
    """
    document = {
        "project": project,
        "adr_uuid": str(ONE),
        "path": FILE,
        "ref": "feature",
        "content": adr(ONE).decode(),
    }
    return client.put(
        "/api/v1/candidates",
        json=document,
        headers={"Authorization": f"Bearer {token}"},
    ).status_code


def test_a_push_token_pushes_into_its_source_only(client: TestClient) -> None:
    """Ensure a token works for the projects of its source until deleted."""
    settings = {"name": "central", "settings": GITLAB}
    assert client.put(CENTRAL, json=settings).status_code == 200
    created = client.post(f"{CENTRAL}/push-tokens", json={"name": "ci"})
    token = created.json()["token"]
    before = client.get(f"{CENTRAL}/push-tokens")

    pushed = _push(client, token, "platform")
    foreign = _push(client, token, "payments")
    candidate = client.get(record_path(ONE, "feature")).json()
    [after] = client.get(f"{CENTRAL}/push-tokens").json()
    client.delete(
        f"/api/v1/spaces/test/sources/{id_of('other')}/push-tokens/{after['id']}"
    )
    still = _push(client, token, "platform")
    deleted = client.delete(f"{CENTRAL}/push-tokens/{after['id']}")

    assert created.status_code == 201
    assert token not in before.text
    assert before.json()[0]["last_used_at"] is None
    assert (pushed, foreign) == (201, 403)
    assert candidate["provenance"]["source"] == "central"
    assert after["last_used_at"] is not None
    assert still == 200
    assert deleted.status_code == 204
    assert _push(client, token, "platform") == 401


def test_a_space_with_verdicts_is_never_deleted(client: TestClient) -> None:
    """Ensure deleting a space with a verdict answers 409, changing nothing."""
    sync_files(client, {"platform": {FILE: adr(ONE)}})
    _decide(client, ONE)

    refused = client.delete("/api/v1/spaces/test")

    assert (refused.status_code, refused.json()["code"]) == (
        409,
        "space_has_verdicts",
    )
    approval = client.get(record_path(ONE)).json()["approval"]
    assert approval["state"] == "accepted"


def test_a_space_without_verdicts_is_deleted_with_its_records(
    client: TestClient,
) -> None:
    """Ensure a deleted space takes its sources and records along."""
    _create_space(client)
    sync_files(client, {"platform": {FILE: adr(ONE), "bad.md": "x"}})

    deleted = client.delete("/api/v1/spaces/test")

    assert deleted.status_code == 204
    assert client.get(record_path(ONE)).status_code == 404
    assert client.get("/api/v1/records").json()["total"] == 0


def test_verdicts_outlive_the_source_and_apply_again(
    client: TestClient,
) -> None:
    """Ensure a removed source leaves the verdicts for the same text."""
    sync_files(client, {"platform": {FILE: adr(ONE)}})
    _decide(client, ONE)

    removed = client.delete(CENTRAL)
    gone = client.get(record_path(ONE)).status_code
    sync_files(client, {"platform": {FILE: adr(ONE)}}, source="other")

    assert (removed.status_code, gone) == (204, 404)
    detail = client.get(record_path(ONE)).json()
    assert detail["provenance"]["source"] == "other"
    assert detail["approval"]["state"] == "accepted"


def test_the_token_of_a_space_runner_is_shown_once(client: TestClient) -> None:
    """Ensure a runner can be created, listed and deleted by managers."""
    runners = "/api/v1/spaces/test/runners"
    created = client.post(runners, json={"name": "office"})
    listed = client.get(runners)
    client.delete(f"{runners}/{created.json()['id']}")

    assert created.status_code == 201
    [runner] = listed.json()
    assert created.json()["token"] not in listed.text
    assert (runner["name"], runner["shared"], runner["online"]) == (
        "office",
        False,
        False,
    )
    assert client.get(runners).json() == []
