"""
HTTP routes of the poll jobs and the namespaces' ingest runners.

"Poll now" asks a namespace's ingest runner to poll: the web itself
never polls. Every route here is session-only: an anonymous caller gets
401 ``not_authenticated`` before anything else.

``POST /api/v1/ns/{namespace}/sources/jobs`` (body ``{"source_id":
...}``, CSRF header) enqueues a poll job of the namespace, or of one of
its registrations, and wakes the namespace's runner. It answers
**202** with the job and a ``Location`` header naming the job; a
pending job that covers the request is answered the same way. The
checks, in order: the catalog file is not loaded: 503
``config_unavailable``; the caller can neither read nor operate the
namespace, or it is not configured: 404 ``namespace_not_found`` (one
answer for both); the caller only reads it: 403
``permission_required``; ``source_id`` is not a registration of the
namespace: 404 ``source_not_found``; it, or the whole namespace, has
nothing to poll: 409 ``not_pollable``. The request is checked against
the web's effective configuration; it needs no synced state, and the
runner checks the job again (:mod:`app.services.poll_jobs`).

``GET /api/v1/ns/{namespace}/sources/jobs/{job_id}`` (``read`` or
``operate`` somewhere) reads a job of a namespace the caller can read
or operate. A hidden or unknown namespace, an unknown job and a job of
another namespace all answer the same 404 ``job_not_found``.

``GET /api/v1/sources/runners`` (``read`` or ``operate`` somewhere)
describes the runner and the newest jobs of each namespace the caller
can read or operate.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Response

from app.auth.deps import SignedInCaller, require_any, require_session
from app.catalog_config import CatalogConfig
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config_access import Permission
from app.schemas.poll_jobs import NamespaceRunnerOut, PollJobIn, PollJobOut
from app.services import poll_jobs
from app.storage.port import CatalogStoreProvider

router = APIRouter(prefix="/api/v1", tags=["sources"])

_read_or_operate = require_any(Permission.READ, Permission.OPERATE)

_ERROR = {"description": "Error body `{detail, code, hint}`."}
_POST_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: _ERROR,
    404: _ERROR,
    409: _ERROR,
    503: _ERROR,
}
_JOB_RESPONSES: dict[int | str, dict[str, Any]] = {403: _ERROR, 404: _ERROR}
_RUNNERS_RESPONSES: dict[int | str, dict[str, Any]] = {403: _ERROR}

_NamespacePath = Annotated[str, Path(description="The namespace.")]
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
    :returns: ``/api/v1/ns/{namespace}/sources/jobs/{id}``.
    """
    return f"/api/v1/ns/{quote(job.namespace, safe='')}/sources/jobs/{job.id}"


@router.post(
    "/ns/{namespace}/sources/jobs",
    response_model=PollJobOut,
    status_code=202,
    responses=_POST_RESPONSES,
)
def request_poll(
    namespace: _NamespacePath,
    body: PollJobIn,
    response: Response,
    caller: SignedInCaller = Depends(require_session),
    jobs: _Jobs = Depends(_jobs),
) -> PollJobOut:
    """
    Ask the namespace's runner to poll it, or one of its registrations.

    Not guarded by :func:`~app.auth.deps.require_any`: a caller without
    any grant on the namespace gets the same 404 as for an unknown one.

    :param namespace: The namespace.
    :param body: The registration to poll, if only one.
    :param response: The response (``Location`` header).
    :param caller: The signed-in caller; their display name is stored
        with the job.
    :param jobs: Storage and configuration.
    :returns: The pending job (HTTP 202).
    """
    request = poll_jobs.PollRequest(
        namespace, body.source_id, caller.principal.display
    )
    job = poll_jobs.request_poll(
        jobs.provider, jobs.config, caller.access, request
    )
    response.headers["Location"] = _location(job)
    return PollJobOut.model_validate(job)


@router.get(
    "/ns/{namespace}/sources/jobs/{job_id}",
    response_model=PollJobOut,
    responses=_JOB_RESPONSES,
)
def get_poll_job(
    namespace: _NamespacePath,
    job_id: _JobIdPath,
    caller: SignedInCaller = Depends(_read_or_operate),
    jobs: _Jobs = Depends(_jobs),
) -> PollJobOut:
    """
    Read a poll job.

    :param namespace: The job's namespace.
    :param job_id: The job id.
    :param caller: The caller, with ``read`` or ``operate`` somewhere.
    :param jobs: Storage and configuration.
    :returns: The job.
    """
    job = poll_jobs.get_job(
        jobs.provider, namespace, job_id, caller.access.sources_visibility
    )
    return PollJobOut.model_validate(job)


@router.get(
    "/sources/runners",
    response_model=list[NamespaceRunnerOut],
    responses=_RUNNERS_RESPONSES,
)
def list_runners(
    caller: SignedInCaller = Depends(_read_or_operate),
    jobs: _Jobs = Depends(_jobs),
) -> list[NamespaceRunnerOut]:
    """
    Describe the runner and newest jobs of each visible namespace.

    :param caller: The caller, with ``read`` or ``operate`` somewhere.
    :param jobs: Storage and configuration.
    :returns: One entry per namespace the caller can read or operate.
    """
    views = poll_jobs.namespace_runners(
        jobs.provider, jobs.config, caller.access.sources_visibility
    )
    return [NamespaceRunnerOut.model_validate(view) for view in views]
