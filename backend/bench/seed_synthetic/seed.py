"""
Synthetic dataset seeding for benchmarking (``python -m bench.seed_synthetic``).

A one-off command that shares the app's code and settings, run against a
throwaway dev/bench database. It generates a deterministic synthetic ADR
corpus (:mod:`bench.seed_synthetic.gen`) and ingests it through the path
that syncs and pushes share (:mod:`app.services.ingest`) in batches,
never with raw SQL. For a share of the ADRs it also stores decisions, by
a synthetic reviewer.

The corpus lands in the space :data:`SPACE`, which :func:`seed_catalog`
creates with one folder source. No runner has that folder, so nothing
ever syncs it.

Safety: the command refuses a database whose name does not look like a
dev/test/bench database unless it is called with ``--force``
(:func:`looks_like_dev_database`).

Public API: :class:`SeedConfig`, :class:`SeedSummary`,
:data:`DEFAULT_BATCH_SIZE`, :data:`SPACE`, :data:`SYNTHETIC_REVIEWER_ID`,
:func:`looks_like_dev_database`, :func:`seed_catalog`.
"""

import datetime
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from purveyor.sources.models import Source
from purveyor.spaces.models import RoleGrant, Space
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.errors import DecisionExistsError
from app.services.ingest import (
    IncomingDocument,
    ingest_document,
    not_indexed_entry,
    prepare_document,
    queue_document,
)
from app.storage.port import (
    CatalogStoreProvider,
    IntakeKind,
    NewDecision,
    RecordState,
)
from app.storage.postgres.store import PostgresStoreProvider
from bench.seed_synthetic.gen import (
    GeneratedCandidate,
    GeneratedDecision,
    GeneratedPublished,
    generate_candidates,
    generate_decisions,
    generate_published,
)

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_BATCH_SIZE",
    "SPACE",
    "SYNTHETIC_REVIEWER_ID",
    "SeedConfig",
    "SeedSummary",
    "looks_like_dev_database",
    "seed_catalog",
]

#: Documents (or decisions) ingested per unit of work.
DEFAULT_BATCH_SIZE = 500

#: Identity asserted for seeded decision events. Never a real token's
#: issuer/subject, so it can never collide with an actual reviewer.
SYNTHETIC_REVIEWER_ID = "synthetic-reviewer"

#: Short name of the space the corpus lands in.
SPACE = "bench"

#: The role that reads the space: the one of the demo's test users.
READER_ROLE = "reader"

#: Ref of the published records.
_REF = "bench"

#: Database name fragments considered safe to seed without ``--force``.
_SAFE_DB_HINTS = ("dev", "test", "bench", "synthetic")

#: Exact database names considered safe (the ephemeral dev/test
#: database of ``task db:up``), in
#: addition to any name containing a :data:`_SAFE_DB_HINTS` fragment.
_SAFE_DB_NAMES = frozenset({"adriano"})

type _Progress = Callable[[str], None]
type _Corpus = tuple[
    list[GeneratedPublished],
    list[GeneratedCandidate],
    list[GeneratedDecision],
]


@dataclass(frozen=True, slots=True, kw_only=True)
class SeedConfig:
    """
    Parameters of one seeding run.

    :param records: Number of published records to generate.
    :param projects: Number of projects to spread them across.
    :param seed: Random seed; a run is fully determined by
        ``(records, projects, seed, candidates_ratio, decisions_ratio)``.
    :param candidates_ratio: Share of identities that also get a
        competing candidate row.
    :param decisions_ratio: Share of identities that get an
        accept/reject decision event.
    :param batch_size: Documents/decisions per database transaction.
    """

    records: int
    projects: int
    seed: int = 42
    candidates_ratio: float = 0.1
    decisions_ratio: float = 0.3
    batch_size: int = DEFAULT_BATCH_SIZE


@dataclass(frozen=True, slots=True, kw_only=True)
class SeedSummary:
    """
    Outcome of one seeding run.

    :param published: Published rows indexed (documents without a valid
        UUID go to the not-indexed list and are not counted).
    :param candidates: Candidate rows ingested.
    :param decisions: Decision events appended.
    """

    published: int
    candidates: int
    decisions: int


def looks_like_dev_database(database_url: str) -> bool:
    """
    Heuristically tell whether a database looks safe to seed.

    :param database_url: The plain DSN. Only the path (database name)
        is inspected; the password is never read.
    :returns: ``True`` if the database name is the ephemeral dev
        database (``adriano``) or contains a dev/test/bench/synthetic
        hint, case-insensitively.
    """
    name = urlsplit(database_url).path.lstrip("/").lower()
    if name in _SAFE_DB_NAMES:
        return True
    return any(hint in name for hint in _SAFE_DB_HINTS)


def _source(sessions: sessionmaker[Session]) -> uuid.UUID:
    """
    Find the source of the corpus, or create it with its space.

    :param sessions: Opens the database.
    :returns: Id of the source.
    """
    with sessions.begin() as session:
        known = session.scalar(
            select(Source.id).join(Space).where(Space.slug == SPACE)
        )
        if known is not None:
            return known
        now = datetime.datetime.now(datetime.UTC)
        space = Space(slug=SPACE, name="Benchmark", created_at=now)
        session.add(space)
        session.flush()
        source = Source(
            space_id=space.id,
            name="synthetic",
            position=0,
            adapter="folder",
            settings={"folder": "synthetic", "path": ""},
            credential_kind="none",
            interval_seconds=900,
            next_sync_at=now,
        )
        grant = RoleGrant(
            space_id=space.id, role=READER_ROLE, permissions=["read"]
        )
        session.add_all([source, grant])
        session.flush()
        return source.id


def _batches[T](items: Sequence[T], size: int) -> list[Sequence[T]]:
    """
    Split *items* into fixed-size batches.

    :param items: Items to split.
    :param size: Maximum batch size.
    :returns: The batches, in order.
    """
    return [items[start : start + size] for start in range(0, len(items), size)]


def _ingest_published(
    provider: CatalogStoreProvider,
    source_id: uuid.UUID,
    docs: Sequence[GeneratedPublished],
    batch_size: int,
    report: _Progress,
) -> int:
    """
    Ingest published documents in batches, each its own unit of work.

    A deliberately broken document without a valid UUID goes to the
    not-indexed list, as in a sync.

    :param provider: Storage provider.
    :param source_id: The source of the corpus.
    :param docs: Generated documents.
    :param batch_size: Documents per transaction.
    :param report: Progress callback.
    :returns: Number of documents indexed.
    """
    count = 0
    for batch in _batches(docs, batch_size):
        with provider.unit_of_work() as store:
            store.lock_space(SPACE)
            for doc in batch:
                prepared = prepare_document(
                    IncomingDocument(
                        source_id=source_id,
                        space=SPACE,
                        project=doc.project,
                        path=doc.path,
                        ref=_REF,
                        read=lambda content=doc.content: content,
                    )
                )
                if prepared.record is None:
                    entry = not_indexed_entry(prepared, IntakeKind.SYNC)
                    queue_document(store, prepared, entry)
                    continue
                ingest_document(store, prepared, RecordState.PUBLISHED)
                count += 1
        report(f"published {count}/{len(docs)}")
    return count


def _ingest_candidates(
    provider: CatalogStoreProvider,
    source_id: uuid.UUID,
    docs: Sequence[GeneratedCandidate],
    batch_size: int,
    report: _Progress,
) -> int:
    """
    Ingest candidate documents in batches, each its own unit of work.

    :param provider: Storage provider.
    :param source_id: The source of the corpus.
    :param docs: Generated candidates.
    :param batch_size: Documents per transaction.
    :param report: Progress callback.
    :returns: Number of candidates ingested.
    """
    count = 0
    for batch in _batches(docs, batch_size):
        with provider.unit_of_work() as store:
            store.lock_space(SPACE)
            for doc in batch:
                prepared = prepare_document(
                    IncomingDocument(
                        source_id=source_id,
                        space=SPACE,
                        project=doc.project,
                        path=doc.path,
                        ref=doc.ref,
                        read=lambda content=doc.content: content,
                    )
                )
                ingest_document(store, prepared, RecordState.CANDIDATE)
                count += 1
        report(f"candidates {count}/{len(docs)}")
    return count


def _append_decisions(
    provider: CatalogStoreProvider,
    decisions: Sequence[GeneratedDecision],
    batch_size: int,
    report: _Progress,
) -> int:
    """
    Append decision events in batches, each its own unit of work.

    Re-running with the same seed is safe: a decision that already exists
    for its (space, UUID, digest) is skipped rather than failing the batch.

    :param provider: Storage provider.
    :param decisions: Generated decisions.
    :param batch_size: Decisions per transaction.
    :param report: Progress callback.
    :returns: Number of decisions newly appended.
    """
    count = 0
    for batch in _batches(decisions, batch_size):
        with provider.unit_of_work() as store:
            for item in batch:
                decision = NewDecision(
                    space=SPACE,
                    adr_uuid=item.adr_uuid,
                    digest=item.digest,
                    action=item.action,
                    actor_id=SYNTHETIC_REVIEWER_ID,
                    actor_display="Synthetic Reviewer",
                    actor_email=None,
                    comment="seeded synthetic decision",
                )
                try:
                    store.append_decision(decision)
                    count += 1
                except DecisionExistsError:
                    logger.debug(
                        "decision for %s already exists; skipping",
                        decision.adr_uuid,
                    )
        report(f"decisions {count}/{len(decisions)}")
    return count


def _generate(seed_config: SeedConfig, report: _Progress) -> _Corpus:
    """
    Generate the corpus of one seed run.

    :param seed_config: Generation parameters.
    :param report: Progress callback.
    :returns: Published records, candidates and decisions.
    """
    published = generate_published(
        records=seed_config.records,
        projects=seed_config.projects,
        seed=seed_config.seed,
        path_prefix="doc/decisions",
    )
    candidates = generate_candidates(
        published,
        ratio=seed_config.candidates_ratio,
        seed=seed_config.seed,
    )
    decisions = generate_decisions(
        published,
        ratio=seed_config.decisions_ratio,
        seed=seed_config.seed,
    )
    report(
        f"generated {len(published)} published, {len(candidates)} "
        f"candidates, {len(decisions)} decisions"
    )
    return published, candidates, decisions


def seed_catalog(
    sessions: sessionmaker[Session],
    seed_config: SeedConfig,
    *,
    progress: _Progress | None = None,
) -> SeedSummary:
    """
    Generate and ingest a deterministic synthetic ADR corpus.

    :param sessions: Opens the target database.
    :param seed_config: Generation and batching parameters.
    :param progress: Called with a short status line after each batch
        and generation step; defaults to a no-op.
    :returns: Counts of what was written.
    """
    report = progress or (lambda _message: None)
    source_id = _source(sessions)
    provider = PostgresStoreProvider(sessions)
    size = seed_config.batch_size
    published, candidates, decisions = _generate(seed_config, report)
    return SeedSummary(
        published=_ingest_published(
            provider, source_id, published, size, report
        ),
        candidates=_ingest_candidates(
            provider, source_id, candidates, size, report
        ),
        decisions=_append_decisions(provider, decisions, size, report),
    )
