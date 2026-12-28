"""Tests for the synthetic benchmark dataset generator and seeder."""

import datetime
import io

from app.cli.common import EXIT_OK, EXIT_USAGE
from app.config import Settings
from app.domain.issues import IssueCode, Severity
from app.domain.records import ParsedRecord, parse_record
from app.domain.visibility import Visibility
from app.storage.port import RecordState, SearchFilters, SearchQuery
from app.storage.postgres.store import PostgresStoreProvider
from bench.seed_synthetic.__main__ import main
from bench.seed_synthetic.gen import (
    GeneratedPublished,
    generate_candidates,
    generate_decisions,
    generate_published,
)
from bench.seed_synthetic.seed import (
    SPACE,
    looks_like_dev_database,
)

_TODAY = datetime.date(2026, 10, 19)
_SPACE = "test"


def _parse(doc: GeneratedPublished) -> ParsedRecord:
    """
    Parse a generated document in the test space.

    :param doc: The generated document.
    :returns: The parsed record.
    """
    return parse_record(
        doc.content,
        filename=doc.path.rsplit("/", 1)[-1],
        space=_SPACE,
    )


def test_generate_published_is_deterministic() -> None:
    """Ensure the same seed and inputs yield byte-identical documents."""
    first = generate_published(records=25, projects=4, seed=7, today=_TODAY)
    second = generate_published(records=25, projects=4, seed=7, today=_TODAY)
    assert [doc.content for doc in first] == [doc.content for doc in second]
    assert [doc.path for doc in first] == [doc.path for doc in second]
    assert [doc.adr_uuid for doc in first] == [doc.adr_uuid for doc in second]


def test_generate_published_different_seed_differs() -> None:
    """Ensure a different seed produces a different corpus."""
    first = generate_published(records=25, projects=4, seed=1, today=_TODAY)
    second = generate_published(records=25, projects=4, seed=2, today=_TODAY)
    assert [doc.content for doc in first] != [doc.content for doc in second]


def test_generated_documents_are_mostly_valid() -> None:
    """Ensure most generated documents parse without validation errors."""
    docs = generate_published(records=200, projects=10, seed=3, today=_TODAY)
    parsed = [_parse(doc) for doc in docs]
    error_count = sum(
        1
        for record in parsed
        for issue in record.issues
        if issue.severity is Severity.ERROR
    )
    # The generator deliberately injects an error-causing issue (missing
    # uuid or a bad date) for ~5% x 2/3 of records; allow generous slack.
    assert error_count / len(docs) < 0.1
    # Body length bounds from the module docstring (decisions only;
    # errata are short RFC-style reports, never a full ADR body).
    for record in parsed:
        if record.erratum is None:
            assert 300 <= len(record.body) <= 3100


def test_generated_errata_parse_with_content_and_no_format_issues() -> None:
    """Ensure synthetic errata parse as errata with no format issues."""
    docs = generate_published(records=300, projects=15, seed=11, today=_TODAY)
    errata = [
        record
        for doc in docs
        for record in (_parse(doc),)
        if record.erratum is not None
    ]
    assert errata, "the seed must generate at least one erratum"
    bad_codes = {
        IssueCode.LEGACY_ERRATUM_FORMAT,
        IssueCode.ERRATUM_MISSING_CORRECTED_TEXT,
    }
    for record in errata:
        assert record.erratum is not None  # narrowed by the filter above
        assert record.erratum.corrected
        found_codes = {issue.code for issue in record.issues}
        assert not found_codes & bad_codes


def test_link_targets_exist_among_earlier_records() -> None:
    """Ensure every authored link targets an earlier record's UUID."""
    docs = generate_published(records=300, projects=15, seed=11, today=_TODAY)
    seen: set = set()
    for doc in docs:
        record = _parse(doc)
        for target in record.links.updates + record.links.obsoletes:
            assert target.uuid in seen, "link target must be an earlier record"
            assert target.space == _SPACE
        if record.links.corrects is not None:
            assert record.links.corrects.uuid in seen
        if doc.adr_uuid is not None:
            seen.add(doc.adr_uuid)


def test_generate_candidates_and_decisions_are_deterministic() -> None:
    """Ensure candidate and decision generation is seed-deterministic."""
    published = generate_published(records=50, projects=5, seed=4, today=_TODAY)
    candidates_a = generate_candidates(published, ratio=0.4, seed=4)
    candidates_b = generate_candidates(published, ratio=0.4, seed=4)
    assert [c.adr_uuid for c in candidates_a] == [
        c.adr_uuid for c in candidates_b
    ]
    decisions_a = generate_decisions(published, ratio=0.4, seed=4)
    decisions_b = generate_decisions(published, ratio=0.4, seed=4)
    assert [(d.adr_uuid, d.action) for d in decisions_a] == [
        (d.adr_uuid, d.action) for d in decisions_b
    ]
    # Every candidate/decision digest matches a real published document.
    published_uuids = {doc.adr_uuid for doc in published}
    assert all(c.adr_uuid in published_uuids for c in candidates_a)
    assert all(d.adr_uuid in published_uuids for d in decisions_a)


def test_looks_like_dev_database() -> None:
    """Ensure the safety heuristic matches dev/test/bench names only."""
    assert looks_like_dev_database("postgresql://u:p@host:5432/adriano_test")
    assert looks_like_dev_database("postgresql://u:p@host:5432/bench_db")
    # The ephemeral `task db:up` dev database, used by `task bench`.
    assert looks_like_dev_database("postgresql://u:p@host:55432/adriano")
    assert not looks_like_dev_database("postgresql://u:p@host:5432/production")


def _search(provider: PostgresStoreProvider, kind: RecordState) -> int:
    """
    Count the records of the seeded space.

    :param provider: Storage of the test database.
    :param kind: Published records or candidates.
    :returns: How many there are.
    """
    query = SearchQuery(
        text=None,
        filters=SearchFilters(spaces=(SPACE,), kind=kind),
        page=1,
        page_size=1,
    )
    with provider.unit_of_work() as store:
        return store.search(
            query, policies={}, visibility=Visibility.internal([SPACE])
        ).total


def test_the_command_seeds_a_space_and_can_run_again(
    test_settings: Settings, provider: PostgresStoreProvider
) -> None:
    """Ensure seeding writes records, candidates and decisions once."""
    arguments = ["--records", "12", "--projects", "3", "--seed", "5"]
    arguments += ["--candidates-ratio", "0.5", "--decisions-ratio", "0.5"]
    first, again = io.StringIO(), io.StringIO()

    codes = [
        main(arguments, settings=test_settings, out=out)
        for out in (first, again)
    ]

    assert codes == [EXIT_OK, EXIT_OK]
    assert _search(provider, RecordState.PUBLISHED) == 12
    candidates = _search(provider, RecordState.CANDIDATE)
    assert candidates > 0
    assert f"seeded 12 published, {candidates} candidates" in first.getvalue()
    assert ", 0 decisions" not in first.getvalue()
    assert ", 0 decisions" in again.getvalue()


def test_cli_refuses_unsafe_database_without_force(
    test_settings: Settings,
) -> None:
    """Ensure the seeder refuses a database that is not dev/bench."""
    unsafe_url = "postgresql://u:p@localhost:55432/production"
    settings = test_settings.model_copy(update={"database_url": unsafe_url})

    code = main(
        ["--records", "5", "--projects", "2"],
        settings=settings,
        out=io.StringIO(),
    )

    assert code == EXIT_USAGE
