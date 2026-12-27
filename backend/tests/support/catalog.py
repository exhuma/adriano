"""
Spaces and sources of the tests, written straight to the database.

A source has a readable name (``central``) and an id made from it
(:func:`source_id`), so tests can name both. The sources are GitLab
sources that read :data:`PROJECTS` at the ref ``local``; no runner exists
unless a test registers one (:mod:`tests.support.runner`).
"""

import datetime
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from purveyor.database import Base as LibraryTables
from purveyor.sources.models import Source
from purveyor.spaces.models import RoleGrant, Space
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.storage.postgres.models import PushTokenRow, SpaceSettingsRow

__all__ = [
    "LIBRARY_TABLES",
    "PROJECTS",
    "SourceSpec",
    "SpaceSpec",
    "add_push_token",
    "add_spaces",
    "set_policy",
    "source_id",
    "space_id",
]

#: The tables of the library, emptied between the tests.
LIBRARY_TABLES = tuple(LibraryTables.metadata.tables)

#: The projects every test source reads.
PROJECTS = ("platform", "payments")

_NAMES = uuid.UUID("5e5e5e5e-0000-4000-8000-000000000001")


def source_id(name: str) -> uuid.UUID:
    """
    Tell the id of a test source.

    :param name: Its name.
    :returns: The id.
    """
    return uuid.uuid5(_NAMES, name)


def space_id(slug: str) -> uuid.UUID:
    """
    Tell the id of a test space.

    :param slug: Its short name.
    :returns: The id.
    """
    return uuid.uuid5(_NAMES, f"space:{slug}")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceSpec:
    """
    A source to create.

    :param name: Its name.
    :param adapter: How it is read.
    :param settings: Its settings.
    """

    name: str
    adapter: str = "gitlab"
    settings: Mapping[str, object] = field(
        default_factory=lambda: {
            "url": "https://git.example",
            "groups": [],
            "projects": list(PROJECTS),
            "ref": "local",
            "path": "",
        }
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SpaceSpec:
    """
    A space to create.

    :param slug: Short name.
    :param name: Display name; default: the short name capitalised.
    :param sources: Its sources; a name stands for a default source.
    :param roles: Linked roles and their permissions.
    :param visibility: Who else sees it.
    :param approval_required: Whether its ADRs need an approval.
    :param allow_self_approval: Whether authors approve their own work.
    """

    slug: str
    name: str = ""
    sources: tuple[str | SourceSpec, ...] = ()
    roles: Mapping[str, Collection[str]] = field(default_factory=dict)
    visibility: str = "members"
    approval_required: bool = True
    allow_self_approval: bool = False


def _rows(spec: SpaceSpec, now: datetime.datetime) -> list[object]:
    """
    Build the rows of a space, the space first.

    :param spec: The space.
    :param now: When it is created.
    :returns: The rows.
    """
    id_ = space_id(spec.slug)
    sources = [
        SourceSpec(name=source) if isinstance(source, str) else source
        for source in spec.sources
    ]
    return [
        Space(
            id=id_,
            slug=spec.slug,
            name=spec.name or spec.slug.title(),
            created_at=now,
        ),
        SpaceSettingsRow(
            space_id=id_,
            visibility=spec.visibility,
            approval_required=spec.approval_required,
            allow_self_approval=spec.allow_self_approval,
        ),
        *(
            RoleGrant(space_id=id_, role=role, permissions=sorted(held))
            for role, held in spec.roles.items()
        ),
        *(
            Source(
                id=source_id(source.name),
                space_id=id_,
                name=source.name,
                position=position,
                adapter=source.adapter,
                settings=dict(source.settings),
                credential_kind="none",
                interval_seconds=900,
                next_sync_at=now,
            )
            for position, source in enumerate(sources)
        ),
    ]


def add_spaces(engine: Engine, *specs: SpaceSpec) -> None:
    """
    Store spaces with their sources, linked roles and settings.

    :param engine: Migrated engine.
    :param specs: The spaces.
    """
    now = datetime.datetime.now(datetime.UTC)
    with Session(engine) as session, session.begin():
        for spec in specs:
            space, *rest = _rows(spec, now)
            session.add(space)
            session.flush()
            session.add_all(rest)
            session.flush()


def add_push_token(engine: Engine, source: str, token_hash: str) -> None:
    """
    Store a push token of a source.

    :param engine: Migrated engine.
    :param source: Name of the source.
    :param token_hash: Hash of the token.
    """
    with Session(engine) as session, session.begin():
        session.add(
            PushTokenRow(
                source_id=source_id(source),
                name="ci",
                token_hash=token_hash,
                created_by="tests",
            )
        )


def set_policy(engine: Engine, slug: str, **values: bool | str) -> None:
    """
    Change settings of a space.

    :param engine: Migrated engine.
    :param slug: Short name of the space.
    :param values: New values by column.
    """
    with Session(engine) as session, session.begin():
        session.execute(
            update(SpaceSettingsRow)
            .where(SpaceSettingsRow.space_id == space_id(slug))
            .values(**values)
        )
