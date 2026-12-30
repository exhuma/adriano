"""
Routes for runners, the programs that read the sources.

The runners of a space belong to its managers, the shared ones to the
admins of the instance. The interface that the runners themselves use is
at :data:`~app.errors.RUNNER_PREFIX`.
"""

import datetime
import uuid

from fastapi import APIRouter
from purveyor.builtin import BUILT_IN_ID
from purveyor.runners.capabilities import EVERY_SPACE, Offer
from purveyor.runners.models import Runner
from purveyor.runners.service import capabilities

from app.routers.management import RESPONSES, Person, Services, SpaceSlug
from app.schemas.sources import NameIn, NewRunnerOut, RunnerOut

router = APIRouter(prefix="/api/v1", tags=["runners"], responses=RESPONSES)

#: A runner asks for work at least every half a minute.
_SILENCE = datetime.timedelta(minutes=2)


def _runner(runner: Runner, space: str | None = None) -> RunnerOut:
    """
    Describe a runner.

    :param runner: The runner.
    :param space: Name only what this space may use; ``None`` names all.
    :returns: The response.
    """
    able = capabilities(runner)
    allowed = {space, EVERY_SPACE}

    def names(offers: tuple[Offer, ...]) -> list[str]:
        """List what may be used."""
        return sorted(
            offer.name
            for offer in offers
            if space is None or not allowed.isdisjoint(offer.spaces)
        )

    seen = runner.last_seen_at
    now = datetime.datetime.now(datetime.UTC)
    return RunnerOut(
        id=runner.id,
        name=runner.name,
        shared=runner.shared,
        built_in=runner.id == BUILT_IN_ID,
        online=seen is not None and now - seen < _SILENCE,
        created_at=runner.created_at,
        last_seen_at=seen,
        adapters=sorted(able.adapters),
        hosts=names(able.hosts),
        folders=names(able.folders),
        credentials=names(able.credentials),
    )


@router.get("/spaces/{space}/runners")
def list_space_runners(
    space: SpaceSlug, user: Person, library: Services
) -> list[RunnerOut]:
    """
    List the runners that may work for a space.

    :param space: Short name of the space.
    :param user: A manager.
    :param library: The services.
    :returns: Its own runners, and the shared ones if it accepts them.
    """
    return [_runner(r, space) for r in library.runners.usable(user, space)]


@router.post("/spaces/{space}/runners", status_code=201)
def create_space_runner(
    space: SpaceSlug, body: NameIn, user: Person, library: Services
) -> NewRunnerOut:
    """
    Create a runner of a space.

    :param space: Short name of the space.
    :param body: Its name.
    :param user: A manager.
    :param library: The services.
    :returns: The runner with its token, shown only here.
    """
    runner, token = library.runners.create(user, space, name=body.name)
    return NewRunnerOut(**_runner(runner).model_dump(), token=token)


@router.delete("/spaces/{space}/runners/{runner_id}", status_code=204)
def delete_space_runner(
    space: SpaceSlug, runner_id: uuid.UUID, user: Person, library: Services
) -> None:
    """
    Delete a runner of a space; its token stops working at once.

    :param space: Short name of the space.
    :param runner_id: Id of the runner.
    :param user: A manager.
    :param library: The services.
    """
    library.runners.delete(user, space, runner_id)


@router.get("/runners")
def list_shared_runners(user: Person, library: Services) -> list[RunnerOut]:
    """
    List the shared runners.

    :param user: An admin of the instance.
    :param library: The services.
    :returns: The runners by name.
    """
    return [_runner(runner) for runner in library.runners.shared(user)]


@router.post("/runners", status_code=201)
def create_shared_runner(
    body: NameIn, user: Person, library: Services
) -> NewRunnerOut:
    """
    Create a runner for all spaces that accept shared runners.

    :param body: Its name.
    :param user: An admin of the instance.
    :param library: The services.
    :returns: The runner with its token, shown only here.
    """
    runner, token = library.runners.create_shared(user, name=body.name)
    return NewRunnerOut(**_runner(runner).model_dump(), token=token)


@router.delete("/runners/{runner_id}", status_code=204)
def delete_shared_runner(
    runner_id: uuid.UUID, user: Person, library: Services
) -> None:
    """
    Delete a shared runner; its token stops working at once.

    :param runner_id: Id of the runner.
    :param user: An admin of the instance.
    :param library: The services.
    """
    library.runners.delete_shared(user, runner_id)
