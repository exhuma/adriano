"""
Sign-in through the ``turnstile`` library, built from the settings.

The library runs the whole sign-in: the OpenID Connect flow, the browser
sessions, the check against requests of other websites and the tokens of
agents, with its routes below ``/auth`` and its own database tables
(``turnstile_*``). This module only hands it Adriano's settings; what a
user may do stays in :mod:`app.auth.access`.

Adriano does not start without a complete configuration: the web server
builds the sign-in at startup, and ``adriano serve`` checks it before it
migrates the database. Commands that serve nobody (``migrate``,
``poll``, ``runner``) need none of these settings.
"""

import datetime

from sqlalchemy.orm import sessionmaker
from turnstile.cipher import Cipher
from turnstile.claims import ClaimNames
from turnstile.provider import ProviderSettings
from turnstile.sessions import Lifetimes
from turnstile.tls import trust
from turnstile.web import SignIn, SignInSettings

from app.config import Settings
from app.database import get_engine
from app.errors import ConfigurationError

__all__ = ["build_sign_in"]

#: The settings without which nobody could sign in.
_REQUIRED = (
    "oidc_issuer",
    "oidc_audience",
    "oidc_client_id",
    "oidc_client_secret",
    "encryption_key",
)


def _required(settings: Settings) -> dict[str, str]:
    """
    Read the settings that must be set.

    :param settings: Application settings.
    :returns: Their values by field name.
    :raises ConfigurationError: Naming every variable that is missing.
    """
    values = settings.model_dump(include=set(_REQUIRED))
    missing = [name for name in _REQUIRED if values[name] is None]
    if missing:
        raise ConfigurationError(
            "sign-in is not configured; set "
            + ", ".join(f"ADRIANO_{name.upper()}" for name in missing)
        )
    return {
        name: value if isinstance(value, str) else value.get_secret_value()
        for name, value in values.items()
    }


def _cipher(key: str) -> Cipher:
    """
    Build the encryption of what the database keeps secret.

    :param key: ``ADRIANO_ENCRYPTION_KEY``.
    :returns: The cipher.
    :raises ConfigurationError: If it is not a usable key.
    """
    try:
        return Cipher(key)
    except ValueError as exc:
        raise ConfigurationError(f"ADRIANO_ENCRYPTION_KEY: {exc}") from exc


def build_sign_in(settings: Settings) -> SignIn:
    """
    Build the sign-in; does not contact the identity provider.

    :param settings: Application settings.
    :returns: The sign-in with its routes and dependencies.
    :raises ConfigurationError: If a setting is missing or unusable.
    """
    values = _required(settings)
    cipher = _cipher(values["encryption_key"])
    try:
        provider = ProviderSettings(
            issuer=values["oidc_issuer"],
            audience=values["oidc_audience"],
            client_id=values["oidc_client_id"],
            client_secret=values["oidc_client_secret"],
            scope=settings.oidc_scope,
            claims=ClaimNames(
                roles=(settings.oidc_roles_claim,),
                admin_roles=settings.oidc_admin_roles,
            ),
            tls=trust(settings.extra_ca_certs or ()),
        )
    except ValueError as exc:
        raise ConfigurationError(
            f"sign-in is not configured correctly: {exc}"
        ) from exc
    return SignIn(
        SignInSettings(
            name="adriano",
            title="Adriano",
            database=sessionmaker(get_engine(str(settings.database_url))),
            cipher=cipher,
            provider=provider,
            lifetimes=Lifetimes(
                idle=datetime.timedelta(minutes=settings.session_idle_minutes),
                longest=datetime.timedelta(hours=settings.session_max_hours),
            ),
        )
    )
