"""
Tests for :class:`app.config.Settings` environment parsing.

Settings are built from an empty working directory so a developer's
``.env`` never leaks into the assertions.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

BLANK_OPTIONAL = [
    "ADRIANO_OIDC_ISSUER",
    "ADRIANO_OIDC_AUDIENCE",
    "ADRIANO_OIDC_CLIENT_ID",
    "ADRIANO_OIDC_CLIENT_SECRET",
    "ADRIANO_ENCRYPTION_KEY",
    "ADRIANO_STATIC_DIR",
    "ADRIANO_FORWARDED_ALLOW_IPS",
    "ADRIANO_EXTRA_CA_CERTS",
]


@pytest.fixture(autouse=True)
def _no_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Run each test from an empty directory (no ``.env`` to read).

    :param monkeypatch: Pytest monkeypatch.
    :param tmp_path: Pytest temporary directory.
    """
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize("name", BLANK_OPTIONAL)
@pytest.mark.parametrize("raw", ["", "   "])
def test_blank_optional_setting_is_none(
    monkeypatch: pytest.MonkeyPatch, name: str, raw: str
) -> None:
    """Ensure an empty or blank optional env var is treated as unset."""
    monkeypatch.setenv(name, raw)

    settings = Settings()

    field = name.removeprefix("ADRIANO_").lower()
    assert getattr(settings, field) is None


def test_non_blank_optional_setting_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure a real optional value passes through unchanged."""
    monkeypatch.setenv("ADRIANO_OIDC_ISSUER", "https://idp.example.com/adr")

    settings = Settings()

    assert settings.oidc_issuer == "https://idp.example.com/adr"


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure a missing ADRIANO_DATABASE_URL fails settings validation."""
    monkeypatch.delenv("ADRIANO_DATABASE_URL")

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


def test_secrets_stay_out_of_the_representation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure logged settings show neither client secret nor key."""
    monkeypatch.setenv("ADRIANO_OIDC_CLIENT_SECRET", "s3cret")
    monkeypatch.setenv("ADRIANO_ENCRYPTION_KEY", "k3y")

    text = repr(Settings())

    assert "s3cret" not in text
    assert "k3y" not in text


def test_admin_roles_split_on_commas(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure ADRIANO_OIDC_ADMIN_ROLES takes comma-separated names."""
    monkeypatch.setenv("ADRIANO_OIDC_ADMIN_ROLES", " admin ,ops,, ")

    assert Settings().oidc_admin_roles == {"admin", "ops"}


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("session_idle_minutes", 480),
        ("session_max_hours", 24),
        ("oidc_admin_roles", frozenset()),
        ("oidc_scope", "openid profile email offline_access"),
        ("static_dir", None),
        ("migrate_on_start", True),
        ("version", "dev"),
        ("workers", 4),
        ("forwarded_allow_ips", None),
        ("poll_interval_minutes", 15),
        ("tls_verify", True),
        ("extra_ca_certs", None),
    ],
)
def test_defaults(field: str, expected: object) -> None:
    """Ensure the session, serving, poll and TLS settings have defaults."""
    assert getattr(Settings(), field) == expected


@pytest.mark.parametrize(
    ("name", "value", "match"),
    [
        ("ADRIANO_SESSION_IDLE_MINUTES", "0", None),
        ("ADRIANO_SESSION_MAX_HOURS", "0", None),
        ("ADRIANO_WORKERS", "0", "workers"),
        ("ADRIANO_POLL_INTERVAL_MINUTES", "-1", "poll_interval_minutes"),
    ],
)
def test_rejected_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, match: str | None
) -> None:
    """Ensure zero lifetimes, zero workers and a negative poll interval fail."""
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match=match):
        Settings()


@pytest.mark.parametrize(("value", "minutes"), [("0", 0), ("60", 60)])
def test_poll_interval_accepts_zero_for_on_request_only(
    monkeypatch: pytest.MonkeyPatch, value: str, minutes: int
) -> None:
    """Ensure 0 (on request only) and longer intervals are accepted."""
    monkeypatch.setenv("ADRIANO_POLL_INTERVAL_MINUTES", value)

    assert Settings().poll_interval_minutes == minutes


def test_tls_verification_can_be_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure ADRIANO_TLS_VERIFY=false turns verification off."""
    monkeypatch.setenv("ADRIANO_TLS_VERIFY", "false")

    settings = Settings()

    assert settings.tls_verify is False


def test_extra_ca_certs_split_on_commas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ensure ADRIANO_EXTRA_CA_CERTS takes comma-separated paths."""
    bundle = tmp_path / "bundle.pem"
    bundle.touch()
    directory = tmp_path / "certs"
    directory.mkdir()
    monkeypatch.setenv("ADRIANO_EXTRA_CA_CERTS", f" {bundle} ,{directory},, ")

    settings = Settings()

    assert settings.extra_ca_certs == (bundle, directory)


def test_extra_ca_certs_reject_missing_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ensure a path that does not exist fails validation, named."""
    present = tmp_path / "ca.pem"
    present.touch()
    missing = tmp_path / "missing.pem"
    monkeypatch.setenv("ADRIANO_EXTRA_CA_CERTS", f"{present},{missing}")

    with pytest.raises(ValidationError) as excinfo:
        Settings()

    message = excinfo.value.errors()[0]["msg"]
    assert "ADRIANO_EXTRA_CA_CERTS" in message
    assert str(missing) in message
    assert str(present) not in message
