"""
Tests of the sync: files a runner delivers become published records.

Every test goes through the HTTP interface for runners
(:mod:`tests.support.runner`) and looks at the result with the API.
"""

import uuid
from typing import BinaryIO

import pytest
from fastapi.testclient import TestClient
from purveyor.errors import NotFoundError
from purveyor.sync.content import StoredFile

from app.services import ingest, sync
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import sign_in
from tests.routers.conftest import adr, record_path, seed
from tests.support.catalog import source_id as id_of
from tests.support.runner import TestRunner, problems_of, sync_files

ONE = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000001")
TWO = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000002")
A, B, C = (f"adr/2024-01-01-{name}.md" for name in "abc")


def _records(client: TestClient) -> dict[str, tuple[str, str]]:
    """
    List the published records.

    :param client: Test client.
    :returns: Source and location (project and path) by UUID.
    """
    found = client.get("/api/v1/records", params={"state": "published"})
    return {
        item["adr_uuid"]: (item["source"], f"{item['project']}/{item['path']}")
        for item in found.json()["items"]
    }


def _not_indexed(client: TestClient) -> dict[str, list[str]]:
    """
    List the files that are not indexed.

    :param client: Test client.
    :returns: The codes of the reasons by path.
    """
    items = client.get("/api/v1/not-indexed").json()["items"]
    return {i["path"]: [r["code"] for r in i["reasons"]] for i in items}


def _approve(client: TestClient, adr_uuid: uuid.UUID) -> None:
    """
    Approve a published record as a reviewer.

    :param client: Test client, a manager again afterwards.
    :param adr_uuid: The ADR.
    """
    sign_in(client, roles=["adr-reviewer"])
    decided = client.post(
        f"{record_path(adr_uuid)}/decisions", json={"action": "accepted"}
    )
    assert decided.status_code == 201, decided.text
    sign_in(client, roles=["manager"])


def _state(client: TestClient, adr_uuid: uuid.UUID) -> str:
    """
    Read the approval state of a published record.

    :param client: Test client.
    :param adr_uuid: The ADR.
    :returns: The state.
    """
    return client.get(record_path(adr_uuid)).json()["approval"]["state"]


def test_files_become_records_and_disappear_with_their_file(
    client: TestClient,
) -> None:
    """Ensure records follow new, changed and deleted files."""
    sync_files(client, {"platform": {A: adr(ONE, title="Old"), B: adr(TWO)}})
    first = _records(client)
    sync_files(client, {"platform": {A: adr(ONE, title="New")}})

    assert first == {
        str(ONE): ("central", f"platform/{A}"),
        str(TWO): ("central", f"platform/{B}"),
    }
    assert set(_records(client)) == {str(ONE)}
    detail = client.get(record_path(ONE)).json()
    assert detail["metadata"]["title"] == "New"
    assert detail["provenance"]["source_url"] == (
        f"https://git.example/platform/{A}"
    )


def test_unchanged_files_are_not_processed_again(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure a sync only parses new files and files that have changed."""
    parsed = []
    real = ingest.prepare_document

    def spy(document: ingest.IncomingDocument) -> ingest.PreparedDocument:
        parsed.append(document.path)
        return real(document)

    monkeypatch.setattr(sync, "prepare_document", spy)
    files = {A: adr(ONE), B: "no frontmatter"}
    sync_files(client, {"platform": files})
    parsed.clear()

    sync_files(client, {"platform": files | {C: adr(TWO)}})

    assert parsed == [C]
    assert set(_records(client)) == {str(ONE), str(TWO)}
    assert problems_of() == [("missing_frontmatter", f"platform/{B}")]


def _spy_on_opening(
    monkeypatch: pytest.MonkeyPatch, *, gone: str | None = None
) -> list[str]:
    """
    Record which files are opened.

    :param monkeypatch: Fixture to patch with.
    :param gone: Path of a file whose content cannot be opened.
    :returns: The paths, filled while the test runs.
    """
    opened: list[str] = []
    real = StoredFile.open

    def spy(self: StoredFile) -> BinaryIO:
        opened.append(self.path)
        if self.path == gone:
            raise NotFoundError("the content is gone; list the files again")
        return real(self)

    monkeypatch.setattr(StoredFile, "open", spy)
    return opened


def test_a_sync_opens_only_the_files_that_changed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure unchanged files are listed but never opened."""
    opened = _spy_on_opening(monkeypatch)
    files = {A: adr(ONE), B: adr(TWO)}
    sync_files(client, {"platform": files})
    opened.clear()

    sync_files(client, {"platform": files})
    assert opened == []

    sync_files(client, {"platform": files | {B: adr(TWO, title="New")}})
    assert opened == [B]


def test_promoting_opens_only_the_file_it_looks_for(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure a waiting file is found without opening its neighbours."""
    sync_files(client, {"platform": {A: adr(ONE)}})
    other = {B: adr(TWO), C: adr(ONE)}
    sync_files(client, {"platform": other}, source="other")
    opened = _spy_on_opening(monkeypatch)

    sync_files(client, {"platform": {}})

    assert opened == [C]
    assert _records(client)[str(ONE)] == ("other", f"platform/{C}")


def test_a_content_that_cannot_be_opened_fails_only_its_document(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure one lost content leaves the other documents alone."""
    _spy_on_opening(monkeypatch, gone=A)

    sync_files(client, {"platform": {A: adr(ONE), B: adr(TWO)}})

    assert set(_records(client)) == {str(TWO)}
    assert problems_of() == [("document_failed", f"platform/{A}")]


def test_a_moved_file_keeps_its_approval(client: TestClient) -> None:
    """Ensure a file moved to another project is the same, approved ADR."""
    sync_files(client, {"platform": {A: adr(ONE)}, "payments": {}})
    _approve(client, ONE)

    sync_files(client, {"platform": {}, "payments": {B: adr(ONE)}})

    assert _records(client) == {str(ONE): ("central", f"payments/{B}")}
    assert _state(client, ONE) == "accepted"


def test_the_indexed_file_keeps_its_uuid(client: TestClient) -> None:
    """Ensure a copy that sorts first waits until the holder is gone."""
    sync_files(client, {"platform": {B: adr(ONE)}})
    both = {A: adr(ONE, title="Copy"), B: adr(ONE)}
    sync_files(client, {"platform": both})
    with_copy = _records(client)
    listed = _not_indexed(client)

    sync_files(client, {"platform": {A: both[A]}})

    assert with_copy == {str(ONE): ("central", f"platform/{B}")}
    assert listed == {A: ["duplicate_uuid"]}
    assert _records(client) == {str(ONE): ("central", f"platform/{A}")}
    assert _not_indexed(client) == {}
    assert problems_of() == []


def test_the_first_of_two_new_files_gets_the_uuid(client: TestClient) -> None:
    """Ensure project and path decide between two new files."""
    sync_files(client, {"platform": {A: adr(ONE)}, "payments": {B: adr(ONE)}})

    assert _records(client) == {str(ONE): ("central", f"payments/{B}")}
    assert problems_of() == [("duplicate_uuid", f"platform/{A}")]


def test_a_holder_that_changes_its_uuid_releases_the_old_one(
    client: TestClient,
) -> None:
    """Ensure the copy takes over when the holder gets a new UUID."""
    files = {A: adr(ONE), B: adr(ONE, title="Copy")}
    sync_files(client, {"platform": files})

    sync_files(client, {"platform": files | {A: adr(TWO)}})

    assert _records(client) == {
        str(ONE): ("central", f"platform/{B}"),
        str(TWO): ("central", f"platform/{A}"),
    }


def test_a_waiting_file_of_another_source_takes_over(
    client: TestClient,
) -> None:
    """Ensure a duplicate in another source is indexed with the next sync."""
    sync_files(client, {"platform": {A: adr(ONE)}})
    sync_files(client, {"platform": {B: adr(ONE)}}, source="other")
    before = _records(client)
    waiting = _not_indexed(client)

    sync_files(client, {"platform": {}})

    assert before == {str(ONE): ("central", f"platform/{A}")}
    assert waiting == {B: ["duplicate_uuid"]}
    assert _records(client) == {str(ONE): ("other", f"platform/{B}")}
    assert _not_indexed(client) == {}


def test_a_waiting_file_takes_over_from_a_removed_source(
    client: TestClient,
) -> None:
    """Ensure removing a source queues a sync of the others."""
    sync_files(client, {"platform": {A: adr(ONE)}})
    sync_files(client, {"platform": {B: adr(ONE)}}, source="other")

    removed = client.delete(f"/api/v1/spaces/test/sources/{id_of('central')}")

    assert removed.status_code == 204
    activity = {
        source["name"]: source["activity"]
        for source in client.get("/api/v1/sources").json()
    }
    assert activity["other"] == "queued"
    sync_files(client, {"platform": {B: adr(ONE)}}, source="other")
    assert _records(client) == {str(ONE): ("other", f"platform/{B}")}


def test_the_not_indexed_list_follows_the_files(client: TestClient) -> None:
    """Ensure repaired and deleted files leave the not-indexed list."""
    broken = {A: "no frontmatter", B: "no frontmatter"}
    sync_files(client, {"platform": broken})
    before = _not_indexed(client)

    sync_files(client, {"platform": {A: adr(ONE)}})

    assert before == {A: ["missing_frontmatter"], B: ["missing_frontmatter"]}
    assert _not_indexed(client) == {}
    assert set(_records(client)) == {str(ONE)}


@pytest.mark.parametrize(
    "result",
    [
        {"complete": False},
        {
            "outcome": "failed",
            "complete": False,
            "problems": [{"code": "unreachable", "message": "no answer"}],
        },
    ],
    ids=["incomplete", "failed"],
)
def test_a_project_that_was_not_read_keeps_its_records(
    client: TestClient, result: dict[str, object]
) -> None:
    """Ensure records only disappear when their project was really read."""
    sync_files(client, {"platform": {A: adr(ONE)}})

    sync_files(client, {}, **result)

    assert set(_records(client)) == {str(ONE)}


def test_a_failing_document_does_not_stop_the_others(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure one document that breaks Adriano leaves the rest alone."""
    sync_files(client, {"platform": {A: adr(ONE, title="Stored")}})
    real = ingest.ingest_document

    def breaks(store, prepared, kind):  # noqa: ANN001, ANN202
        result = real(store, prepared, kind)
        if prepared.document.path == A:
            raise RuntimeError("a bug")
        return result

    monkeypatch.setattr(sync, "ingest_document", breaks)
    sync_files(client, {"platform": {A: adr(ONE, title="Bad"), B: adr(TWO)}})

    assert set(_records(client)) == {str(ONE), str(TWO)}
    assert client.get(record_path(ONE)).json()["metadata"]["title"] == "Stored"
    assert problems_of() == [("document_failed", f"platform/{A}")]


def test_a_sync_leaves_candidates_and_other_sources_alone(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure an empty source only loses its own published records."""
    sync_files(client, {"platform": {A: adr(ONE)}}, source="other")
    sync_files(client, {"platform": {B: adr(TWO)}})
    with provider.unit_of_work() as store:
        seed(
            store,
            ref="feature",
            content=adr(TWO, title="Proposal"),
            kind=RecordState.CANDIDATE,
        )

    sync_files(client, {"platform": {}})

    assert set(_records(client)) == {str(ONE)}
    assert client.get(record_path(TWO, "feature")).status_code == 200


def test_delivered_files_count_when_the_sync_has_ended(
    client: TestClient,
) -> None:
    """Ensure delivered files count only when the sync is finished."""
    runner = TestRunner(client, "central")
    runner.deliver("platform", {A: adr(ONE)})
    during = _records(client)
    runner.finish()

    assert during == {}
    assert set(_records(client)) == {str(ONE)}
