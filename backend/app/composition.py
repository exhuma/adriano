"""
Dependencies that give the routes their storage.

Each request opens its own transactions and ends them before the answer
is sent, so a caller who got an answer can rely on what it says.
"""

from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import get_sessions
from app.spaces.library import Library
from app.storage.port import CatalogStoreProvider
from app.storage.postgres.store import PostgresStoreProvider

__all__ = ["get_library", "get_store_provider"]


def get_store_provider(
    sessions: sessionmaker[Session] = Depends(get_sessions),
) -> CatalogStoreProvider:
    """
    FastAPI dependency: the storage of the catalog.

    :param sessions: Creates the sessions.
    :returns: The provider.
    """
    return PostgresStoreProvider(sessions)


def get_library(
    request: Request,
    sessions: sessionmaker[Session] = Depends(get_sessions),
    settings: Settings = Depends(get_settings),
) -> Iterator[Library]:
    """
    FastAPI dependency: the management services, in one transaction.

    Use it with ``scope="function"``: the transaction then ends before
    the answer is sent. An error in the route undoes everything.

    :param request: The request.
    :param sessions: Creates the sessions.
    :param settings: Application settings (how many spaces one may create).
    :returns: The services.
    """
    with sessions.begin() as session:
        yield Library(
            session,
            request.app.state.source_cipher,
            spaces_per_person=settings.spaces_per_person,
        )
