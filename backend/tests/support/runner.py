"""
A runner for the tests, speaking the HTTP interface of the library.

Tests that need indexed files deliver them the way a real runner does:
:func:`sync_files` lets the source be read now and hands over the files.
``tests/spaces/test_real_runner.py`` runs the real program instead.
"""

import datetime
import hashlib
from collections.abc import Mapping
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from purveyor.runners.capabilities import EVERY_SPACE
from purveyor.runners.models import Runner
from purveyor.sources.models import Source
from purveyor.sync.models import Job, JobState
from purveyor.tokens import hash_token
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.database import get_engine
from app.errors import RUNNER_PREFIX
from tests.conftest import TEST_DATABASE_URL
from tests.support.catalog import source_id

ACCEPT = "application/vnd.purveyor.runner+json; v=1.0"
TOKEN = "runner-token-of-the-tests"

#: Files by project, then by path.
type Files = Mapping[str, Mapping[str, str | bytes]]


def _prepare(name: str) -> None:
    """
    Make a source the only one that waits for a runner.

    :param name: Its name.
    """
    now = datetime.datetime.now(datetime.UTC)
    later = now + datetime.timedelta(days=1)
    with Session(get_engine(TEST_DATABASE_URL)) as session, session.begin():
        known = select(Runner).where(Runner.token_hash == hash_token(TOKEN))
        if session.scalar(known) is None:
            session.add(
                Runner(
                    name="tests", token_hash=hash_token(TOKEN), created_at=now
                )
            )
        session.execute(delete(Job).where(Job.state == JobState.QUEUED))
        session.execute(update(Source).values(next_sync_at=later))
        session.execute(
            update(Source)
            .where(Source.id == source_id(name))
            .values(next_sync_at=now)
        )


class TestRunner:
    """
    Does the jobs of one source, over HTTP.

    :ivar job: The job in progress.
    """

    __test__ = False

    def __init__(self, client: TestClient, source: str) -> None:
        """
        Register, and take the job of a source.

        :param client: Test client.
        :param source: Name of the source.
        """
        self._client = client
        _prepare(source)
        host = {"name": "git.example", "spaces": [EVERY_SPACE]}
        self.send(
            "PUT", "/runner", json={"adapters": ["gitlab"], "hosts": [host]}
        )
        self.job = self.send("POST", "/claims", json={"wait_seconds": 0}).json()

    def send(self, method: str, path: str, **options: Any) -> Response:
        """
        Send a request that must work.

        :param method: HTTP method.
        :param path: Path below the interface.
        :param options: Body.
        :returns: The response.
        """
        response = self._client.request(
            method,
            RUNNER_PREFIX + path,
            headers={"Authorization": f"Bearer {TOKEN}", "Accept": ACCEPT},
            **options,
        )
        assert response.is_success, response.text
        return response

    def _job_path(self, rest: str) -> str:
        """
        Build a path of the job.

        :param rest: What follows the job.
        :returns: The path.
        """
        return f"/jobs/{self.job['id']}/{rest}?attempt={self.job['attempt']}"

    def deliver(self, project: str, files: Mapping[str, str | bytes]) -> None:
        """
        Deliver every file of a project.

        :param project: The project.
        :param files: Content by path.
        """
        contents = {
            path: text.encode() if isinstance(text, str) else text
            for path, text in files.items()
        }
        key = project.replace("/", "-")
        listed = self.send(
            "PUT",
            self._job_path(f"collections/{key}"),
            json={
                "name": project,
                "revision": "r1",
                "problems": [],
                "files": [
                    {
                        "path": path,
                        "size": len(content),
                        "version": hashlib.sha256(content).hexdigest(),
                        "url": f"https://git.example/{project}/{path}",
                    }
                    for path, content in contents.items()
                ],
            },
        )
        for path in listed.json()["wanted"]:
            self.send(
                "PUT",
                self._job_path(f"collections/{key}/files/{path}"),
                content=contents[path],
            )

    def finish(self, **result: Any) -> None:
        """
        End the job, by default with every project read.

        :param result: Other fields of the result.
        """
        body = {"outcome": "succeeded", "complete": True} | result
        self.send("PUT", self._job_path("result"), json=body)


def sync_files(
    client: TestClient,
    files: Files,
    *,
    source: str = "central",
    **result: Any,
) -> None:
    """
    Read a source: it holds exactly *files* now.

    :param client: Test client.
    :param files: Its files.
    :param source: Name of the source.
    :param result: Other fields of the result.
    """
    runner = TestRunner(client, source)
    for project, contents in files.items():
        runner.deliver(project, contents)
    runner.finish(**result)


def problems_of(source: str = "central") -> list[tuple[str, str]]:
    """
    Read what the latest sync of a source reported.

    :param source: Name of the source.
    :returns: Code and subject of each problem.
    """
    with Session(get_engine(TEST_DATABASE_URL)) as session:
        job = session.scalars(
            select(Job)
            .where(Job.source_id == source_id(source))
            .order_by(Job.created_at.desc())
        ).first()
    assert job is not None
    return [(p["code"], p["subject"]) for p in job.problems]


def fail_sync(source: str, message: str) -> None:
    """
    Store a sync of a source that failed just now.

    :param source: Name of the source.
    :param message: What went wrong.
    """
    now = datetime.datetime.now(datetime.UTC)
    problem = {"code": "unreachable", "subject": "", "message": message}
    with Session(get_engine(TEST_DATABASE_URL)) as session, session.begin():
        session.add(
            Job(
                source_id=source_id(source),
                state=JobState.FAILED,
                created_at=now,
                finished_at=now,
                problems=[problem],
            )
        )
