"""
Push tokens: what a CI job needs to push candidates to one source.

Managers create them per source. A token is shown once and stored as a
hash; :mod:`app.services.intake` checks it. It opens nothing else.
"""

import uuid
from collections.abc import Sequence

from purveyor.identity import Principal
from purveyor.sources.models import Source
from purveyor.texts import checked_name
from purveyor.tokens import hash_token, new_token
from sqlalchemy import delete, select

from app.errors import NotFoundError
from app.spaces.library import Library
from app.storage.postgres.models import PushTokenRow

__all__ = ["create_push_token", "delete_push_token", "list_push_tokens"]


def _managed_source(
    library: Library, user: Principal, slug: str, source_id: uuid.UUID
) -> uuid.UUID:
    """
    Check that the user manages the space of a source.

    :param library: The services.
    :param user: Who asks.
    :param slug: Short name of the space.
    :param source_id: Id of the source.
    :returns: The id of the source.
    :raises NotFoundError: If the space has no such source.
    """
    space = library.spaces.managed(user, slug)
    source = library.session.get(Source, source_id)
    if source is None or source.space_id != space.id:
        raise NotFoundError("the space has no such source", code="not_found")
    return source.id


def list_push_tokens(
    library: Library, user: Principal, slug: str, source_id: uuid.UUID
) -> Sequence[PushTokenRow]:
    """
    List the push tokens of a source.

    :param library: The services.
    :param user: A manager of the space.
    :param slug: Short name of the space.
    :param source_id: Id of the source.
    :returns: The tokens, oldest first.
    """
    source = _managed_source(library, user, slug, source_id)
    return library.session.scalars(
        select(PushTokenRow)
        .where(PushTokenRow.source_id == source)
        .order_by(PushTokenRow.created_at, PushTokenRow.id)
    ).all()


def create_push_token(
    library: Library,
    user: Principal,
    slug: str,
    source_id: uuid.UUID,
    name: str,
) -> tuple[PushTokenRow, str]:
    """
    Create a push token for a source.

    :param library: The services.
    :param user: A manager of the space.
    :param slug: Short name of the space.
    :param source_id: Id of the source.
    :param name: What the token is for.
    :returns: The stored token and its value, which can't be read again.
    """
    source = _managed_source(library, user, slug, source_id)
    token = new_token("push")
    row = PushTokenRow(
        source_id=source,
        name=checked_name(name),
        token_hash=hash_token(token),
        created_by=user.subject,
    )
    library.session.add(row)
    library.session.flush()
    library.session.refresh(row)
    return row, token


def delete_push_token(
    library: Library,
    user: Principal,
    slug: str,
    source_id: uuid.UUID,
    token_id: uuid.UUID,
) -> None:
    """
    Delete a push token; it stops working at once.

    :param library: The services.
    :param user: A manager of the space.
    :param slug: Short name of the space.
    :param source_id: Id of the source.
    :param token_id: Id of the token; an unknown one is ignored.
    """
    source = _managed_source(library, user, slug, source_id)
    library.session.execute(
        delete(PushTokenRow).where(
            PushTokenRow.source_id == source, PushTokenRow.id == token_id
        )
    )
