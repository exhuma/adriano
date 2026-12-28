"""Tests that Adriano does not start with an unusable sign-in."""

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.errors import ConfigurationError
from app.main import create_app


@pytest.mark.parametrize(
    "field",
    [
        "oidc_issuer",
        "oidc_audience",
        "oidc_client_id",
        "oidc_client_secret",
        "encryption_key",
    ],
)
def test_a_missing_setting_is_named(
    test_settings: Settings, field: str
) -> None:
    """Ensure the application refuses to start without each setting."""
    settings = test_settings.model_copy(update={field: None})

    with pytest.raises(ConfigurationError) as refused:
        create_app(settings)

    assert refused.value.message.endswith(f"; set ADRIANO_{field.upper()}")


@pytest.mark.parametrize(
    ("field", "value", "named"),
    [
        (
            "encryption_key",
            SecretStr("not-a-key"),
            "ADRIANO_ENCRYPTION_KEY",
        ),
        ("oidc_roles_claim", "realm_access..roles", "empty key"),
    ],
)
def test_an_unusable_setting_is_explained(
    test_settings: Settings, field: str, value: object, named: str
) -> None:
    """Ensure a wrong value stops the start with a reason."""
    settings = test_settings.model_copy(update={field: value})

    with pytest.raises(ConfigurationError, match=named) as refused:
        create_app(settings)

    assert "not-a-key" not in refused.value.message
