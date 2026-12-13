"""
Role names of the loaded catalog, for the dev-login presets.

Used only by the dev-only ``GET /auth/dev/roles``
(:mod:`app.routers.auth_dev`, mounted only when dev auth is enabled).
It lists the roles the ``access`` blocks grant something to, with what
they grant on which namespace (top-level grants count for every
namespace), and, per namespace, the role names its approval policy
accepts as reviewers -- never the reviewer users (``issuer|subject``
pairs), which a sign-in preset cannot use anyway, and never the
pseudo-role :data:`~app.config_access.SIGNED_IN_ROLE`, which every
signed-in user holds whatever their roles, so there is nothing to pick.

Public API: :class:`DevRole`, :class:`DevRoleNamespace`,
:class:`DevNamespaceReviewers`, :class:`DevRoleCatalog`,
:func:`dev_role_catalog`.
"""

from dataclasses import dataclass

from app.catalog_config import CatalogConfig, NamespaceConfig, Permission
from app.config_access import SIGNED_IN_ROLE

__all__ = [
    "DevNamespaceReviewers",
    "DevRole",
    "DevRoleCatalog",
    "DevRoleNamespace",
    "dev_role_catalog",
]


@dataclass(frozen=True, slots=True)
class DevRoleNamespace:
    """
    What one role grants on one namespace.

    :param id: Namespace id.
    :param permissions: Permissions granted there, sorted.
    """

    id: str
    permissions: tuple[Permission, ...]


@dataclass(frozen=True, slots=True)
class DevRole:
    """
    One role granted access.

    :param name: Role name as it appears in the roles claim.
    :param permissions: Every permission it grants on some namespace,
        sorted.
    :param namespaces: What it grants per namespace, in configuration
        order.
    """

    name: str
    permissions: tuple[Permission, ...]
    namespaces: tuple[DevRoleNamespace, ...]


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

    :param roles: Roles granted access, sorted by name.
    :param namespaces: Reviewer roles per namespace, in configuration
        order.
    """

    roles: tuple[DevRole, ...]
    namespaces: tuple[DevNamespaceReviewers, ...]


def _role(name: str, namespaces: tuple[NamespaceConfig, ...]) -> DevRole:
    """
    Describe what one role grants.

    :param name: Role name.
    :param namespaces: The configured namespaces.
    :returns: The role with its grants per namespace.
    """
    granted = tuple(
        DevRoleNamespace(id=ns.id, permissions=tuple(sorted(permissions)))
        for ns in namespaces
        if (permissions := ns.grants.permissions_for([name]))
    )
    every = {p for namespace in granted for p in namespace.permissions}
    return DevRole(
        name=name, permissions=tuple(sorted(every)), namespaces=granted
    )


def dev_role_catalog(config: CatalogConfig | None) -> DevRoleCatalog:
    """
    Collect the role names of the loaded catalog.

    :param config: The loaded configuration, or ``None`` when the app
        lifespan did not run.
    :returns: The roles granted access and the reviewer roles of every
        namespace, without the pseudo-role; both empty when nothing was
        loaded.
    """
    if config is None:
        return DevRoleCatalog(roles=(), namespaces=())
    names = {role for ns in config.namespaces for role in ns.grants.roles}
    roles = tuple(
        _role(name, config.namespaces)
        for name in sorted(names - {SIGNED_IN_ROLE})
    )
    namespaces = tuple(
        DevNamespaceReviewers(
            id=namespace_id,
            reviewer_roles=tuple(
                sorted(policy.reviewer_roles - {SIGNED_IN_ROLE})
            )
            if policy is not None
            else (),
        )
        for namespace_id, policy in config.policies().items()
    )
    return DevRoleCatalog(roles=roles, namespaces=namespaces)
