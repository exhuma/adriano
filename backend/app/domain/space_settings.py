"""What the managers of a space decide about reading and approval."""

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.approval import Policy


class SpaceVisibility(StrEnum):
    """
    Who reads a space besides the people with a permission in it.

    - ``members``: nobody;
    - ``signed_in``: everyone signed in, fully;
    - ``public``: everyone, at the published level (ADR 0028).
    """

    MEMBERS = "members"
    SIGNED_IN = "signed_in"
    PUBLIC = "public"


@dataclass(frozen=True, slots=True)
class SpaceSettings:
    """
    The settings of a space; the defaults are those of a new one.

    :param visibility: Who else reads the space.
    :param policy: What the space decides about approval.
    """

    visibility: SpaceVisibility = SpaceVisibility.MEMBERS
    policy: Policy = field(default_factory=Policy)
