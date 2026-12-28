"""The NUL character, which PostgreSQL text cannot hold."""

from pydantic import AfterValidator

NUL = "\x00"


def _without_nul(value: str) -> str:
    """
    Refuse a text with a NUL character.

    :param value: The text.
    :returns: The text.
    :raises ValueError: If it holds one.
    """
    if NUL in value:
        raise ValueError("must not contain a NUL character")
    return value


#: Annotates every text of a request body that is stored.
WithoutNul = AfterValidator(_without_nul)
