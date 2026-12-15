"""Golden tests: the source type registry."""

from pathlib import Path

import pytest

from app.sources.port import ConfigErrorCode, SourceConfigError
from app.sources.registry import (
    SUPPORTED_TYPES,
    SourceSettings,
    SourceTypeRegistry,
    default_registry,
)


def settings(type_: str, **options: object) -> SourceSettings:
    """
    Build source settings of one type.

    :param type_: Source type name.
    :param options: Type-specific options.
    :returns: The settings.
    """
    return SourceSettings(
        id="i",
        type=type_,
        path="doc/decisions",
        published_ref="main",
        scope={},
        options=options,  # type: ignore[arg-type]
        base_dir=Path("/base"),
    )


def error_of(
    registry: SourceTypeRegistry, s: SourceSettings
) -> tuple[ConfigErrorCode, str]:
    """
    Validate and return the config error code and message.

    :param registry: Registry.
    :param s: Settings.
    :returns: Code and message.
    """
    with pytest.raises(SourceConfigError) as exc:
        registry.validate(s, {"T": "v"})
    return exc.value.config_code, str(exc.value)


def test_default_registry_registers_both_types() -> None:
    """Ensure gitlab and filesystem are registered, none pending."""
    registry = default_registry()

    assert SUPPORTED_TYPES == ("filesystem", "gitlab")
    assert registry.available == ("filesystem", "gitlab")


def test_filesystem_validation() -> None:
    """Ensure filesystem settings validate with the current messages."""
    registry = default_registry()

    binding = registry.validate(settings("filesystem", root="rel"), {})
    assert binding.required_env == ()
    assert binding.open_adapter is not None
    assert binding.in_scope("any/project")
    assert error_of(registry, settings("filesystem")) == (
        ConfigErrorCode.INVALID_SETTINGS,
        "root: Field required",
    )
    assert error_of(registry, settings("filesystem", root="/a", x=1)) == (
        ConfigErrorCode.INVALID_SETTINGS,
        "x: Extra inputs are not permitted",
    )


def test_gitlab_validation() -> None:
    """Ensure gitlab settings validate with the current messages."""
    registry = default_registry()

    assert error_of(registry, settings("gitlab")) == (
        ConfigErrorCode.INVALID_SETTINGS,
        "base_url: Field required; token_env: Field required",
    )
    assert error_of(
        registry, settings("gitlab", base_url="https://g", token_env="T")
    ) == (
        ConfigErrorCode.INVALID_SETTINGS,
        "scope: Value error, name at least one group or project",
    )


def test_openers_false_strips_adapter_only() -> None:
    """Ensure openers=False keeps the binding but drops the opener."""
    binding = default_registry(openers=False).validate(
        settings("filesystem", root="/abs"), {}
    )

    assert binding.open_adapter is None
    assert binding.in_scope("p")


def test_unknown_type() -> None:
    """Ensure an unknown type lists the supported ones."""
    assert error_of(default_registry(), settings("bogus")) == (
        ConfigErrorCode.UNKNOWN_TYPE,
        "unknown source type 'bogus'; supported: filesystem, gitlab",
    )


def test_pending_type_is_unavailable_until_registered() -> None:
    """Ensure a pending type yields TYPE_UNAVAILABLE, then works."""
    registry = SourceTypeRegistry(pending=SUPPORTED_TYPES)

    assert registry.available == ()
    assert error_of(registry, settings("gitlab")) == (
        ConfigErrorCode.TYPE_UNAVAILABLE,
        "source type 'gitlab' is not available yet in this build "
        "(its adapter is not implemented)",
    )
    assert error_of(registry, settings("zzz")) == (
        ConfigErrorCode.UNKNOWN_TYPE,
        "unknown source type 'zzz'; supported: filesystem, gitlab",
    )
    default = default_registry()
    registry.register("filesystem", default._validators["filesystem"])
    assert registry.available == ("filesystem",)
    assert registry.validate(settings("filesystem", root="r"), {})
    assert error_of(registry, settings("gitlab"))[0] is (
        ConfigErrorCode.TYPE_UNAVAILABLE
    )
