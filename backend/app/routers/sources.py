"""
Routes for the sources of spaces and their push tokens.

``GET /sources`` tells every reader how the sources of their spaces are
doing; problems are only shown to managers. Everything below
``/spaces/{space}/sources`` is for managers: list, add, change, remove,
reorder and sync now, and the push tokens of a source.

A change queues a sync; the next runner that can read the source takes it.
"""

import datetime
import uuid
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends
from purveyor.sources.models import Source
from purveyor.sources.service import (
    NO_CREDENTIAL,
    Credential,
    RunnerCredential,
    StoredCredential,
)

from app.auth.access import Permission
from app.auth.deps import SignedInCaller, require_any
from app.composition import get_store_provider
from app.domain.visibility import Visibility
from app.routers.management import RESPONSES, Person, Services, SpaceSlug
from app.schemas.sources import (
    CredentialOut,
    ManagedSourceOut,
    NameIn,
    NewPushTokenOut,
    NoCredentialIn,
    PushTokenOut,
    RunnerCredentialIn,
    SourceChangeIn,
    SourceIn,
    SourceOrderIn,
    SourceOut,
    StoredCredentialIn,
)
from app.services import sources_view
from app.spaces import push_tokens
from app.spaces.library import Library
from app.storage.port import CatalogStoreProvider
from app.storage.postgres.store import PostgresCatalogStore

router = APIRouter(prefix="/api/v1", tags=["sources"], responses=RESPONSES)


def _now() -> datetime.datetime:
    """
    Read the clock.

    :returns: The current time.
    """
    return datetime.datetime.now(datetime.UTC)


@router.get("/sources")
def list_sources(
    caller: Annotated[SignedInCaller, Depends(require_any([Permission.READ]))],
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> list[SourceOut]:
    """
    List the sources of every space the caller reads.

    :param caller: The caller, with ``read`` somewhere.
    :param provider: Storage provider.
    :returns: The sources by space, each space in its own order.
    """
    with provider.unit_of_work() as store:
        summaries = sources_view.list_sources(
            store,
            _now(),
            visibility=caller.access.read_visibility,
            managed=caller.access.manage,
        )
    return [SourceOut.model_validate(summary) for summary in summaries]


def _managed(
    library: Library, space: str, sources: list[Source]
) -> list[ManagedSourceOut]:
    """
    Describe sources to a manager, with how they are doing.

    :param library: The services; the caller has checked the permission.
    :param space: Short name of the space.
    :param sources: The sources.
    :returns: The responses in the same order.
    """
    summaries = {
        summary.id: SourceOut.model_validate(summary)
        for summary in sources_view.list_sources(
            PostgresCatalogStore(library.session),
            _now(),
            visibility=Visibility.internal([space]),
            managed=[space],
        )
    }
    return [
        ManagedSourceOut(
            **summaries[source.id].model_dump(),
            settings=source.settings,
            credential=_credential_out(source),
            runner_id=source.runner_id,
            interval_seconds=source.interval_seconds,
        )
        for source in sources
    ]


def _credential_out(source: Source) -> CredentialOut:
    """
    Describe how a source is read, without any secret.

    :param source: The source.
    :returns: The response.
    """
    kind = cast(Literal["none", "runner", "stored"], source.credential_kind)
    return CredentialOut(
        kind=kind, name=source.credential if kind == "runner" else None
    )


def _credential(
    given: NoCredentialIn | RunnerCredentialIn | StoredCredentialIn | None,
) -> Credential | None:
    """
    Translate the credential of a request.

    :param given: The credential; ``None`` keeps the present one.
    :returns: What the library expects.
    """
    match given:
        case RunnerCredentialIn():
            return RunnerCredential(given.name)
        case StoredCredentialIn():
            return StoredCredential(given.token)
        case NoCredentialIn():
            return NO_CREDENTIAL
        case _:
            return None


@router.get("/spaces/{space}/sources")
def list_space_sources(
    space: SpaceSlug, user: Person, library: Services
) -> list[ManagedSourceOut]:
    """
    List the sources of a space with their settings.

    :param space: Short name of the space.
    :param user: A manager.
    :param library: The services.
    :returns: The sources in their order.
    """
    return _managed(library, space, list(library.sources.list(user, space)))


@router.post("/spaces/{space}/sources", status_code=201)
def add_source(
    space: SpaceSlug, body: SourceIn, user: Person, library: Services
) -> ManagedSourceOut:
    """
    Add a source after the others and queue its first sync.

    :param space: Short name of the space.
    :param body: The new source.
    :param user: A manager.
    :param library: The services.
    :returns: The source.
    """
    source = library.sources.add(
        user,
        space,
        name=body.name,
        adapter=body.adapter,
        settings=body.settings,
        credential=_credential(body.credential) or NO_CREDENTIAL,
        runner_id=body.runner_id,
        interval=datetime.timedelta(seconds=body.interval_seconds),
    )
    return _managed(library, space, [source])[0]


@router.put("/spaces/{space}/sources/order", status_code=204)
def reorder_sources(
    space: SpaceSlug, body: SourceOrderIn, user: Person, library: Services
) -> None:
    """
    Put the sources in an order; it decides which waiting file gets a UUID.

    :param space: Short name of the space.
    :param body: The new order.
    :param user: A manager.
    :param library: The services.
    """
    library.sources.reorder(user, space, body.order)


@router.put("/spaces/{space}/sources/{source_id}")
def change_source(
    space: SpaceSlug,
    source_id: uuid.UUID,
    body: SourceChangeIn,
    user: Person,
    library: Services,
) -> ManagedSourceOut:
    """
    Change a source and queue a sync.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param body: What can change.
    :param user: A manager.
    :param library: The services.
    :returns: The source.
    """
    source = library.sources.update(
        user,
        space,
        source_id,
        name=body.name,
        settings=body.settings,
        credential=_credential(body.credential),
        runner_id=body.runner_id,
        interval=datetime.timedelta(seconds=body.interval_seconds),
    )
    return _managed(library, space, [source])[0]


@router.delete("/spaces/{space}/sources/{source_id}", status_code=204)
def remove_source(
    space: SpaceSlug, source_id: uuid.UUID, user: Person, library: Services
) -> None:
    """
    Remove a source with its records; verdicts stay.

    The other sources of the space are read again: one of them may have
    a file that waited for the UUID of a removed record.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param user: A manager.
    :param library: The services.
    """
    library.sources.remove(user, space, source_id)
    for other in library.sources.list(user, space):
        library.sources.sync_now(user, space, other.id)


@router.post("/spaces/{space}/sources/{source_id}/sync", status_code=204)
def sync_now(
    space: SpaceSlug, source_id: uuid.UUID, user: Person, library: Services
) -> None:
    """
    Queue a sync, unless one is waiting already.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param user: A manager.
    :param library: The services.
    """
    library.sources.sync_now(user, space, source_id)


@router.get("/spaces/{space}/sources/{source_id}/push-tokens")
def list_push_tokens(
    space: SpaceSlug, source_id: uuid.UUID, user: Person, library: Services
) -> list[PushTokenOut]:
    """
    List the push tokens of a source.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param user: A manager.
    :param library: The services.
    :returns: The tokens without their values, oldest first.
    """
    tokens = push_tokens.list_push_tokens(library, user, space, source_id)
    return [PushTokenOut.model_validate(token) for token in tokens]


@router.post("/spaces/{space}/sources/{source_id}/push-tokens", status_code=201)
def create_push_token(
    space: SpaceSlug,
    source_id: uuid.UUID,
    body: NameIn,
    user: Person,
    library: Services,
) -> NewPushTokenOut:
    """
    Create a token for a CI job to push candidates with.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param body: What the token is for.
    :param user: A manager.
    :param library: The services.
    :returns: The token with its value, shown only here.
    """
    row, token = push_tokens.create_push_token(
        library, user, space, source_id, body.name
    )
    return NewPushTokenOut(
        **PushTokenOut.model_validate(row).model_dump(), token=token
    )


@router.delete(
    "/spaces/{space}/sources/{source_id}/push-tokens/{token_id}",
    status_code=204,
)
def delete_push_token(
    space: SpaceSlug,
    source_id: uuid.UUID,
    token_id: uuid.UUID,
    user: Person,
    library: Services,
) -> None:
    """
    Delete a push token; it stops working at once.

    :param space: Short name of the space.
    :param source_id: Id of the source.
    :param token_id: Id of the token.
    :param user: A manager.
    :param library: The services.
    """
    push_tokens.delete_push_token(library, user, space, source_id, token_id)
