"""Unit tests for :class:`app.auth.access.CallerAccess` and its sources."""

import pytest

from app.auth.access import (
    CallerAccess,
    caller_access,
    policy_eligibility,
)
from app.catalog_config import (
    CatalogConfig,
    ConfigFileStatus,
    Grants,
    NamespaceConfig,
    PolicyConfig,
)
from app.config_access import SIGNED_IN_ROLE
from app.domain.approval import Policy, PolicyStatus
from app.domain.visibility import Visibility

#: Reads ``a`` and operates ``b``.
ACCESS = CallerAccess(read=frozenset({"a"}), operate=frozenset({"b"}))

POLICY = PolicyConfig(
    PolicyStatus.CONFIGURED,
    Policy(
        id="global",
        version=1,
        required=True,
        reviewer_roles=frozenset({"adr-reviewer"}),
        allow_self_approval=False,
    ),
)


def test_catalog_reads_see_only_read_namespaces() -> None:
    """Ensure the catalog visibility leaves operated namespaces out."""
    assert ACCESS.visibility == Visibility(full=frozenset({"a"}))


def test_sources_listing_sees_read_and_operated_namespaces() -> None:
    """Ensure registrations and counts show for read and for operate."""
    expected = Visibility(full=frozenset({"a", "b"}))

    assert ACCESS.sources_visibility == expected


def test_read_visibility_covers_only_read_namespaces() -> None:
    """Ensure operate never makes a record decidable."""
    assert ACCESS.read_visibility == Visibility(full=frozenset({"a"}))


def test_no_grant_sees_nothing() -> None:
    """Ensure a caller without grants gets empty visibilities."""
    access = CallerAccess()

    assert {
        access.visibility,
        access.sources_visibility,
        access.read_visibility,
    } == {Visibility()}


def test_published_namespaces_join_only_the_catalog_visibility() -> None:
    """Ensure the published level reaches catalog reads, nothing else."""
    access = CallerAccess(
        read=frozenset({"a"}),
        operate=frozenset({"b"}),
        published=frozenset({"p"}),
    )

    assert access.visibility == Visibility(
        full=frozenset({"a"}), published=frozenset({"p"})
    )
    assert access.sources_visibility == Visibility(full=frozenset({"a", "b"}))
    assert access.read_visibility == Visibility(full=frozenset({"a"}))


def test_comparing_needs_read() -> None:
    """Ensure only a read grant lets a caller compare revisions."""
    access = CallerAccess(
        read=frozenset({"a"}),
        operate=frozenset({"b"}),
        published=frozenset({"p"}),
    )

    assert [access.can_read(ns) for ns in ("a", "b", "p", "x")] == [
        True,
        False,
        False,
        False,
    ]


def test_comparing_follows_the_full_level() -> None:
    """Ensure a caller compares exactly where it reads fully."""
    access = CallerAccess(
        read=frozenset({"a"}),
        operate=frozenset({"b"}),
        published=frozenset({"p"}),
    )

    assert [access.can_read(ns) for ns in ("a", "b", "p", "x")] == [
        access.visibility.reads_fully(ns) for ns in ("a", "b", "p", "x")
    ]


def _namespace(namespace: str, grants: Grants) -> NamespaceConfig:
    """
    Build a configured namespace without an approval policy.

    :param namespace: Namespace id.
    :param grants: Its grants.
    :returns: The namespace.
    """
    return NamespaceConfig(
        id=namespace,
        title=namespace.title(),
        policy=PolicyConfig(PolicyStatus.MISSING),
        grants=grants,
    )


#: ``private`` and ``open`` (public) grant read to ``reader``;
#: ``company`` grants read to every signed-in user; ``ops`` (public)
#: grants operate to every signed-in user.
CONFIG = CatalogConfig(
    path="catalog.yaml",
    file_status=ConfigFileStatus.OK,
    namespaces=(
        _namespace("private", Grants(read=frozenset({"reader"}))),
        _namespace("open", Grants(read=frozenset({"reader"}), public=True)),
        _namespace("company", Grants(read=frozenset({SIGNED_IN_ROLE}))),
        _namespace(
            "ops", Grants(operate=frozenset({SIGNED_IN_ROLE}), public=True)
        ),
    ),
)


@pytest.mark.parametrize("roles", [(), (SIGNED_IN_ROLE,)])
def test_anonymous_caller_sees_public_namespaces_published(
    roles: tuple[str, ...],
) -> None:
    """Ensure an anonymous caller holds no role, not even the pseudo-role."""
    access = caller_access(CONFIG, roles, signed_in=False)

    assert access == CallerAccess(published=frozenset({"open", "ops"}))
    assert access.visibility == Visibility(published=frozenset({"open", "ops"}))


def test_signed_in_caller_holds_the_pseudo_role() -> None:
    """Ensure every signed-in caller gets the grants of adriano:signed-in."""
    access = caller_access(CONFIG, (), signed_in=True)

    assert access == CallerAccess(
        read=frozenset({"company"}),
        operate=frozenset({"ops"}),
        published=frozenset({"open", "ops"}),
    )


def test_readable_public_namespace_is_not_published_level() -> None:
    """Ensure a reader of a public namespace sees all of it, fully."""
    access = caller_access(CONFIG, ("reader",), signed_in=True)

    assert access.read == {"private", "open", "company"}
    assert access.published == {"ops"}


def test_no_configuration_grants_nothing_to_anybody() -> None:
    """Ensure no configuration means no visibility, signed in or not."""
    assert caller_access(None, ("reader",), signed_in=True) == CallerAccess()
    assert caller_access(None, (), signed_in=False) == CallerAccess()


@pytest.mark.parametrize(
    ("policy", "roles", "eligible"),
    [
        (None, ["adr-reviewer"], False),
        (PolicyConfig(PolicyStatus.INVALID), ["adr-reviewer"], False),
        (POLICY, ["adr-reviewer"], True),
        (POLICY, ["admin"], False),
    ],
)
def test_policy_eligibility(
    policy: PolicyConfig | None, roles: list[str], eligible: bool
) -> None:
    """Ensure eligibility follows the policy's reviewer roles only."""
    result = policy_eligibility(policy, roles)

    assert result.eligible is eligible
    assert result.reason
