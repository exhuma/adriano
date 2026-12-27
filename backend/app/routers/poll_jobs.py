"""
HTTP routes of the poll jobs and the spaces' ingest runners.

"Poll now" asks a space's ingest runner to poll: the web itself
never polls. An anonymous caller gets 401 on every route here before
anything else; asking for a poll also needs a person, not an agent.

``POST /api/v1/spaces/{space}/sources/jobs`` (body ``{"source_id":
...}``, CSRF header) enqueues a poll job of the space, or of one of
its registrations, and wakes the space's runner. It answers
**202** with the job and a ``Location`` header naming the job; a
pending job that covers the request is answered the same way. The
checks, in order: the catalog file is not loaded: 503
``config_unavailable``; the caller can neither read nor operate the
space, or it is not configured: 404 ``space_not_found`` (one
answer for both); the caller only reads it: 403
``permission_required``; ``source_id`` is not a registration of the
space: 404 ``source_not_found``; it, or the whole space, has
nothing to poll: 409 ``not_pollable``. The request is checked against
the web's effective configuration; it needs no synced state, and the
runner checks the job again (:mod:`app.services.poll_jobs`).

``GET /api/v1/spaces/{space}/sources/jobs/{job_id}`` (``read`` or
``operate`` somewhere) reads a job of a space the caller can read
or operate. A hidden or unknown space, an unknown job and a job of
another space all answer the same 404 ``job_not_found``.

``GET /api/v1/sources/runners`` (``read`` or ``operate`` somewhere)
describes the runner and the newest jobs of each space the caller
can read or operate.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Response

from app.auth.deps import SignedInCaller, require_person
from app.catalog_config import CatalogConfig
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.routers.request_params import error_responses, read_or_operate
from app.schemas.poll_jobs import PollJobIn, PollJobOut, SpaceRunnerOut
from app.services import poll_jobs
from app.storage.port import CatalogStoreProvider

router = APIRouter(prefix="/api/v1", tags=["sources"])

_POST_RESPONSES = error_responses(403, 404, 409, 503)
_JOB_RESPONSES = error_responses(403, 404)
_RUNNERS_RESPONSES = error_responses(403)

_SpacePath = Annotated[str, Path(description="The space.")]
_JobIdPath = Annotated[uuid.UUID, Path(description="The job id.")]


@dataclass(frozen=True, slots=True)
class _Jobs:
    """
    What the job routes read and write.

    :param provider: Storage provider.
    :param config: The effective configuration, ``None`` if the
        lifespan did not run.
    """

    provider: CatalogStoreProvider
    config: CatalogConfig | None


def _jobs(
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> _Jobs:
    """
    FastAPI dependency: the storage and configuration of the job routes.

    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state.
    :returns: Both.
    """
    return _Jobs(provider, runtime.config if runtime is not None else None)


def _location(job: poll_jobs.PollJobView) -> str:
    """
    Build the address of a job.

    :param job: The job.
    :returns: ``/api/v1/spaces/{space}/sources/jobs/{id}``.
    """
    return f"/api/v1/spaces/{quote(job.space, safe='')}/sources/jobs/{job.id}"


@router.post(
    "/spaces/{space}/sources/jobs",
    response_model=PollJobOut,
    status_code=202,
    responses=_POST_RESPONSES,
)
def request_poll(
    space: _SpacePath,
    body: PollJobIn,
    response: Response,
    caller: SignedInCaller = Depends(require_person),
    jobs: _Jobs = Depends(_jobs),
) -> PollJobOut:
    """
    Ask the space's runner to poll it, or one of its registrations.

    Not guarded by :func:`~app.auth.deps.require_any`: a caller without
    any grant on the space gets the same 404 as for an unknown one.

    :param space: The space.
    :param body: The registration to poll, if only one.
    :param response: The response (``Location`` header).
    :param caller: The signed-in caller; their display name is stored
        with the job.
    :param jobs: Storage and configuration.
    :returns: The pending job (HTTP 202).
    """
    request = poll_jobs.PollRequest(
        space, body.source_id, caller.principal.display_name
    )
    job = poll_jobs.request_poll(
        jobs.provider, jobs.config, caller.access, request
    )
    response.headers["Location"] = _location(job)
    return PollJobOut.model_validate(job)


@router.get(
    "/spaces/{space}/sources/jobs/{job_id}",
    response_model=PollJobOut,
    responses=_JOB_RESPONSES,
)
def get_poll_job(
    space: _SpacePath,
    job_id: _JobIdPath,
    caller: SignedInCaller = Depends(read_or_operate),
    jobs: _Jobs = Depends(_jobs),
) -> PollJobOut:
    """
    Read a poll job.

    :param space: The job's space.
    :param job_id: The job id.
    :param caller: The caller, with ``read`` or ``operate`` somewhere.
    :param jobs: Storage and configuration.
    :returns: The job.
    """
    job = poll_jobs.get_job(
        jobs.provider, space, job_id, caller.access.sources_visibility
    )
    return PollJobOut.model_validate(job)


@router.get(
    "/sources/runners",
    response_model=list[SpaceRunnerOut],
    responses=_RUNNERS_RESPONSES,
)
def list_runners(
    caller: SignedInCaller = Depends(read_or_operate),
    jobs: _Jobs = Depends(_jobs),
) -> list[SpaceRunnerOut]:
    """
    Describe the runner and newest jobs of each visible space.

    :param caller: The caller, with ``read`` or ``operate`` somewhere.
    :param jobs: Storage and configuration.
    :returns: One entry per space the caller can read or operate.
    """
    views = poll_jobs.space_runners(
        jobs.provider, jobs.config, caller.access.sources_visibility
    )
    return [SpaceRunnerOut.model_validate(view) for view in views]
