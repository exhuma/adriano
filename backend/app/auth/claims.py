"""
The authenticated principal, mapped from verified token claims.

The session's verified claims -- the IdP access token's, or a dev
session's -- become a :class:`Principal` through
:func:`principal_from_claims`:

- ``issuer`` / ``subject`` -- ``iss`` / ``sub`` (required).
- ``display`` -- ``name``, else ``preferred_username``, else ``sub``.
- ``email`` -- ``email``, unless the token says
  ``email_verified: false`` (then ``None``).
- ``roles`` -- the list of strings at the dotted
  ``ADRIANO_OIDC_ROLES_CLAIM`` path (default ``roles``; Keycloak:
  ``realm_access.roles``). A missing path or a non-list value yields no
  roles; non-string items are ignored.

Public API: :class:`Principal`, :func:`principal_from_claims`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.errors import AuthenticationError

__all__ = ["Principal", "principal_from_claims"]


@dataclass(frozen=True, slots=True)
class Principal:
    """
    The authenticated caller, from verified token claims.

    :param issuer: Token ``iss``.
    :param subject: Token ``sub``.
    :param display: Human-readable name.
    :param email: Email, if the token carries one (not marked
        unverified).
    :param roles: Role names, sorted and unique.
    """

    issuer: str
    subject: str
    display: str
    email: str | None
    roles: tuple[str, ...]


def _claim_at(claims: Mapping[str, Any], path: str) -> object:
    """
    Follow a dotted path through nested claim mappings.

    :param claims: Verified claims.
    :param path: Dotted path.
    :returns: The value, or ``None`` if the path does not exist.
    """
    value: object = claims
    for part in path.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)  # pyright: ignore[reportUnknownMemberType]
    return value


def _roles(claims: Mapping[str, Any], path: str) -> tuple[str, ...]:
    """
    Extract the role names at the configured claim path.

    :param claims: Verified claims.
    :param path: Dotted roles claim path.
    :returns: Sorted, unique role names.
    """
    value = _claim_at(claims, path)
    if not isinstance(value, list):
        return ()
    items: list[object] = list(value)  # pyright: ignore[reportUnknownArgumentType]
    return tuple(sorted({item for item in items if isinstance(item, str)}))


def _text(claims: Mapping[str, Any], key: str) -> str | None:
    """
    Read a non-empty string claim.

    :param claims: Verified claims.
    :param key: Claim name.
    :returns: The value, or ``None``.
    """
    value = claims.get(key)
    return value if isinstance(value, str) and value else None


def principal_from_claims(
    claims: Mapping[str, Any], *, roles_claim: str
) -> Principal:
    """
    Map verified claims to a :class:`Principal`.

    :param claims: Verified claims (``iss`` and ``sub`` present).
    :param roles_claim: Dotted roles claim path.
    :returns: The principal.
    :raises AuthenticationError: If ``iss`` or ``sub`` is not a string.
    """
    issuer = _text(claims, "iss")
    subject = _text(claims, "sub")
    if issuer is None or subject is None:
        raise AuthenticationError(
            "token lacks a usable iss or sub claim", code="invalid_token"
        )
    email = _text(claims, "email")
    if claims.get("email_verified") is False:
        email = None
    display = (
        _text(claims, "name") or _text(claims, "preferred_username") or subject
    )
    return Principal(
        issuer=issuer,
        subject=subject,
        display=display,
        email=email,
        roles=_roles(claims, roles_claim),
    )
