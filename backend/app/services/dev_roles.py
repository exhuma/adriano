"""
Role names of the loaded catalog, for the dev-login presets.

Used only by the dev-only ``GET /auth/dev/roles``
(:mod:`app.routers.auth_dev`, mounted only when dev auth is enabled).
It lists the ``rbac`` roles with their permissions and, per namespace,
the role names its approval policy accepts as reviewers -- never the
reviewer users (``issuer|subject`` pairs), which a sign-in preset
cannot use anyway.

Public API: :class:`DevRole`, :class:`DevNamespaceReviewers`,
:class:`DevRoleCatalog`, :func:`dev_role_catalog`.
"""

from dataclasses import dataclass

from app.catalog_config import CatalogConfig, Permission

__all__ = [
    "DevNamespaceReviewers",
    "DevRole",
    "DevRoleCatalog",
    "dev_role_catalog",
]


@dataclass(frozen=True, slots=True)
class DevRole:
    """
    One ``rbac`` role.

    :param name: Role name as it appears in the roles claim.
    :param permissions: Permissions it grants, sorted.
    """

    name: str
    permissions: tuple[Permission, ...]


@dataclass(frozen=True, slots=True)
class DevNamespaceReviewers:
    """
    The reviewer roles of one namespace's approval policy.

    :param id: Namespace id.
    :param reviewer_roles: Reviewer roles, sorted; empty when the
        namespace's policy is missing or invalid.
    """

    id: str
    reviewer_roles: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DevRoleCatalog:
    """
    The role names a dev sign-in can usefully assert.

    :param roles: ``rbac`` roles, sorted by name.
    :param namespaces: Reviewer roles per namespace, in configuration
        order.
    """

    roles: tuple[DevRole, ...]
    namespaces: tuple[DevNamespaceReviewers, ...]


def dev_role_catalog(config: CatalogConfig | None) -> DevRoleCatalog:
    """
    Collect the role names of the loaded catalog.

    :param config: The loaded configuration, or ``None`` when the app
        lifespan did not run.
    :returns: The ``rbac`` roles and the reviewer roles of every
        namespace; both empty when nothing was loaded.
    """
    if config is None:
        return DevRoleCatalog(roles=(), namespaces=())
    roles = tuple(
        DevRole(name=name, permissions=tuple(sorted(permissions)))
        for name, permissions in sorted(config.rbac.roles.items())
    )
    namespaces = tuple(
        DevNamespaceReviewers(
            id=namespace_id,
            reviewer_roles=tuple(sorted(policy.reviewer_roles))
            if policy is not None
            else (),
        )
        for namespace_id, policy in config.policies().items()
    )
    return DevRoleCatalog(roles=roles, namespaces=namespaces)
