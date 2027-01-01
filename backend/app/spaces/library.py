"""
Adriano's side of the ``purveyor`` library.

:class:`Library` bundles the library's services over one session, whose
transaction the caller ends (:func:`app.composition.get_library`).
"""

from dataclasses import replace
from functools import cached_property

from purveyor.cipher import Cipher
from purveyor.identity import Principal as LibraryUser
from purveyor.runners.service import RunnerService
from purveyor.sources.service import SourceService
from purveyor.spaces import SpacePolicy
from purveyor.spaces.service import SpaceService
from sqlalchemy.orm import Session
from turnstile.identity import Principal

from app.auth.access import Permission

__all__ = ["POLICY", "Library", "library_user"]

#: The library adds its own permission to manage.
POLICY = SpacePolicy(
    permissions=frozenset({Permission.READ.value, Permission.REVIEW.value})
)


def library_user(user: Principal) -> LibraryUser:
    """
    Describe a signed-in person to the library.

    :param user: The person.
    :returns: The same person.
    """
    return LibraryUser(
        subject=user.id,
        display_name=user.display_name,
        roles=user.roles,
        is_admin=user.is_admin,
    )


class Library:
    """
    The services of the library over one session.

    :param session: The session.
    :param cipher: Encrypts the access tokens of sources.
    :param spaces_per_person: How many spaces somebody may create who is
        no administrator.
    """

    def __init__(
        self, session: Session, cipher: Cipher, *, spaces_per_person: int
    ) -> None:
        """
        Work in *session*, whose transaction the caller ends.

        :param session: The session.
        :param cipher: Encrypts the access tokens of sources.
        :param spaces_per_person: How many spaces somebody may create who
            is no administrator.
        """
        self.session = session
        self.spaces = SpaceService(
            session, replace(POLICY, spaces_per_person=spaces_per_person)
        )
        self._cipher = cipher

    @cached_property
    def sources(self) -> SourceService:
        """
        The service for sources.

        :returns: The service.
        """
        return SourceService(self.session, self.spaces, self._cipher)

    @cached_property
    def runners(self) -> RunnerService:
        """
        The service for runners.

        :returns: The service.
        """
        return RunnerService(self.session, self.spaces)
