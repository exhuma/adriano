"""Application configuration loaded from the environment.

All runtime configuration is sourced from a single
``pydantic-settings`` :class:`Settings` class. Every environment
variable is prefixed with ``ADRIANO_`` to avoid collisions with other
services, and the settings object is instantiated once per process
through :func:`get_settings`.

Invalid configuration fails loudly: a missing or malformed
``ADRIANO_DATABASE_URL`` raises a ``ValidationError`` when the settings
are built, i.e. at process start. What sign-in needs is checked where
the web server starts (:mod:`app.auth.sign_in`), so the commands that
serve nobody run without it.
"""

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings sourced from the environment.

    :cvar database_url: Plain ``postgresql://`` DSN for the
        application database, validated at startup. Required: there is
        no default. The SQLAlchemy ``+psycopg`` dialect modifier is
        injected at runtime, never stored here.
    :cvar oidc_issuer: Address of the identity provider, exactly as
        its tokens name it (``iss``). The web server needs it, like
        the audience, the client id and secret and
        :attr:`encryption_key`.
    :cvar oidc_audience: Expected ``aud`` claim of access tokens.
    :cvar oidc_roles_claim: Dotted path to the roles claim in the
        access token.
    :cvar oidc_admin_roles: Roles whose holders run the instance.
        Comma-separated in the environment.
    :cvar oidc_sign_in_roles: Roles whose holders may sign in, besides
        the admins. Comma-separated in the environment; empty lets
        everybody in whom the identity provider lets in.
    :cvar oidc_client_id: Client id of the backend at the IdP.
    :cvar oidc_client_secret: Client secret of the backend at the IdP
        (confidential client). Never logged or served.
    :cvar oidc_scope: Scopes requested at sign-in. ``offline_access``
        asks for a refresh token, which keeps the session usable after
        the first access token expires.
    :cvar encryption_key: Key encrypting the secrets in the database:
        the tokens of the browser sessions and the access tokens of
        sources (:mod:`app.keys`). Generate one with
        ``openssl rand -base64 32 | tr '+/' '-_'``.
    :cvar session_idle_minutes: A session ends after this many minutes
        without a request.
    :cvar session_max_hours: A session ends this many hours after
        sign-in, however active it is.
    :cvar space_creator_roles: Roles whose holders may create spaces.
        Comma-separated in the environment; empty lets everybody who is
        signed in create one.
    :cvar spaces_per_person: How many spaces somebody may create who is
        no admin.
    :cvar built_in_runner: Whether each web process starts a runner that
        reads the sources of the spaces that accept shared runners.
    :cvar runner_config: Configuration file of the built-in runner, for
        folders, hosts and credentials.
    :cvar static_dir: Directory holding the built SPA (``index.html``,
        ``assets/``). When set, the API process also serves the SPA and
        ``/config.js`` (see :mod:`app.web`); unset, it serves the API
        only.
    :cvar extra_ca_certs: PEM files (bundles allowed) and directories
        (their ``*.pem`` and ``*.crt`` files) whose certificates
        outbound HTTPS trusts in addition to the standard set, e.g. an
        internal CA. Comma-separated in the environment; every path
        must exist. Unset (or blank) trusts the standard set only.
        The sign-in (:mod:`app.auth.sign_in`) and the built-in runner
        (:mod:`app.spaces.runners`) use them.
    :cvar migrate_on_start: Whether ``adriano serve`` applies the
        database migrations (under an advisory lock) before starting
        the server.
    :cvar version: Application version reported by ``/healthz`` and
        the OpenAPI document; set from the image build.
    :cvar serve_port: Port of the web server: ``adriano serve`` listens
        there, and the built-in runner asks there for work.
    :cvar workers: Number of Uvicorn worker processes started by
        ``adriano serve``.
    :cvar forwarded_allow_ips: Comma-separated proxy addresses whose
        ``X-Forwarded-*`` headers Uvicorn trusts (``adriano serve``);
        unset keeps Uvicorn's default (``127.0.0.1``).
    """

    model_config = SettingsConfigDict(
        env_prefix="ADRIANO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: PostgresDsn

    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_roles_claim: str = "roles"
    oidc_admin_roles: Annotated[frozenset[str], NoDecode] = frozenset()
    oidc_sign_in_roles: Annotated[frozenset[str], NoDecode] = frozenset()
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None
    oidc_scope: str = "openid profile email offline_access"

    encryption_key: SecretStr | None = None
    session_idle_minutes: int = Field(default=480, ge=1)
    session_max_hours: int = Field(default=24, ge=1)

    space_creator_roles: Annotated[frozenset[str], NoDecode] = frozenset()
    spaces_per_person: int = Field(default=10, ge=1)
    built_in_runner: bool = True
    runner_config: Path | None = None

    static_dir: Path | None = None
    migrate_on_start: bool = True
    extra_ca_certs: Annotated[tuple[Path, ...] | None, NoDecode] = None
    version: str = "dev"
    serve_port: int = Field(default=8000, ge=1, le=65535)
    workers: int = Field(default=4, ge=1)
    forwarded_allow_ips: str | None = None

    @field_validator(
        "oidc_issuer",
        "oidc_audience",
        "oidc_client_id",
        "oidc_client_secret",
        "encryption_key",
        "runner_config",
        "static_dir",
        "forwarded_allow_ips",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """
        Treat an empty or whitespace-only optional string as unset.

        ``docker compose`` passes ``${NAME:-}`` as an empty string, not
        as an absent variable. Both must count as not configured.

        :param value: The raw input value.
        :returns: ``None`` for a blank string, else *value* unchanged.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "oidc_admin_roles",
        "oidc_sign_in_roles",
        "space_creator_roles",
        mode="before",
    )
    @classmethod
    def _split_roles(cls, value: object) -> object:
        """
        Split a comma-separated list of roles.

        :param value: The raw input: a string from the environment, or
            a collection of roles.
        :returns: The non-blank entries, or *value* unchanged when it
            is not a string.
        :raises ValueError: If a value names no role. Counting it as
            unset would let everybody in.
        """
        if not isinstance(value, str):
            return value
        roles = frozenset(filter(None, map(str.strip, value.split(","))))
        if value.strip() and not roles:
            raise ValueError("names no role; remove it or fill it in")
        return roles

    @field_validator("extra_ca_certs", mode="before")
    @classmethod
    def _split_paths(cls, value: object) -> object:
        """
        Split a comma-separated path list; blank means unset.

        :param value: The raw input: a string from the environment, or
            an iterable of paths.
        :returns: A tuple of the non-blank entries, ``None`` when there
            are none, or *value* unchanged when it is of another type.
        """
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, Iterable):
            return value
        entries = tuple(str(item).strip() for item in value)
        paths = tuple(Path(entry) for entry in entries if entry)
        return paths or None

    @field_validator("extra_ca_certs")
    @classmethod
    def _check_paths_exist(
        cls, value: tuple[Path, ...] | None
    ) -> tuple[Path, ...] | None:
        """
        Reject an extra CA path that does not exist.

        The files themselves are read later, where they are used.

        :param value: The paths, ``None`` when unset.
        :returns: *value* unchanged.
        :raises ValueError: If a path does not exist.
        """
        missing = [str(path) for path in value or () if not path.exists()]
        if missing:
            raise ValueError(
                "ADRIANO_EXTRA_CA_CERTS: no such file or directory: "
                + ", ".join(missing)
            )
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide cached :class:`Settings` instance.

    :returns: The lazily constructed, memoised settings object.
    """
    return Settings()  # pyright: ignore[reportCallIssue]
