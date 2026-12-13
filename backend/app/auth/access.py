"""
What a caller may read and operate, per namespace.

:class:`CallerAccess` holds the namespaces a caller can read and the
ones they can operate. Its :attr:`~CallerAccess.visibility` is what the
caller passes to every storage read (:mod:`app.storage.port`), so the
grants are enforced at the one access choke point.

Grants come from the ``rbac`` section of ``catalog.yaml``
(:class:`~app.catalog_config.RbacConfig`): a role that grants ``read``
reads every configured namespace, a role that grants ``operate``
operates every configured namespace. Namespaces that are not
configured are visible to nobody. Without a loaded configuration
nothing is granted.

Public API: :class:`CallerAccess`, :func:`caller_access`.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.catalog_config import CatalogConfig, Permission
from app.domain.visibility import Visibility

__all__ = ["CallerAccess", "caller_access"]


@dataclass(frozen=True, slots=True)
class CallerAccess:
    """
    The namespaces a caller may read and operate.

    ``operate`` does not imply ``read``.

    :param read: Namespaces whose records the caller may read.
    :param operate: Namespaces whose registrations the caller may poll.
    """

    read: frozenset[str] = frozenset()
    operate: frozenset[str] = frozenset()

    @property
    def visibility(self) -> Visibility:
        """
        The visibility the caller reads the catalog with.

        :returns: Full visibility of the readable namespaces.
        """
        return Visibility(full=self.read)

    def can_read(self, namespace: str) -> bool:
        """
        Tell whether the caller may read a namespace.

        :param namespace: Namespace id.
        :returns: ``True`` with a ``read`` grant on it.
        """
        return namespace in self.read

    def can_operate(self, namespace: str) -> bool:
        """
        Tell whether the caller may operate a namespace.

        :param namespace: Namespace id.
        :returns: ``True`` with an ``operate`` grant on it.
        """
        return namespace in self.operate


def caller_access(
    config: CatalogConfig | None, roles: Iterable[str]
) -> CallerAccess:
    """
    Collect what a caller's roles grant.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (grants nothing).
    :param roles: Role names from the verified token.
    :returns: The caller's access.
    """
    if config is None:
        return CallerAccess()
    granted = config.rbac.permissions_for(roles)
    every = frozenset(namespace.id for namespace in config.namespaces)
    none: frozenset[str] = frozenset()
    return CallerAccess(
        read=every if Permission.READ in granted else none,
        operate=every if Permission.OPERATE in granted else none,
    )
