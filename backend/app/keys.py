"""
Encryption keys, derived from ``ADRIANO_ENCRYPTION_KEY``.

The libraries for the sign-in and for the sources both encrypt secrets
with the key they are given and don't mark whose secret it is. With the
same key, a secret of one could be read as a secret of the other, so each
gets a key of its own.
"""

import base64

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.config import Settings
from app.errors import ConfigurationError

__all__ = ["derived_key"]

_LENGTH = 32


def derived_key(settings: Settings, purpose: str) -> str:
    """
    Derive the key of one library.

    :param settings: Application settings.
    :param purpose: Name of the library.
    :returns: A key in the form the libraries expect; always the same
        one for the same encryption key and purpose.
    :raises ConfigurationError: If ``ADRIANO_ENCRYPTION_KEY`` is missing
        or not usable.
    """
    if settings.encryption_key is None:
        raise ConfigurationError("set ADRIANO_ENCRYPTION_KEY")
    try:
        secret = base64.urlsafe_b64decode(
            settings.encryption_key.get_secret_value()
        )
    except ValueError:
        secret = b""
    if len(secret) != _LENGTH:
        raise ConfigurationError(
            f"ADRIANO_ENCRYPTION_KEY: the key must be {_LENGTH} bytes in "
            "url-safe Base64"
        )
    derived = HKDF(
        algorithm=SHA256(), length=_LENGTH, salt=None, info=purpose.encode()
    ).derive(secret)
    return base64.urlsafe_b64encode(derived).decode()
