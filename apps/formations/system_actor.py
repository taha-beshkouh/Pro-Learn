"""Reserved staff user for automatic formation and seat filling."""

from apps.accounts.models import User
from apps.formations.exceptions import FormationDomainError


SYSTEM_FORMATION_ACTOR_EMAIL = "system-formation@prolearn.invalid"


class SystemFormationActorUnavailable(FormationDomainError):
    """The reserved system actor is missing or is not a login-incapable staff user."""


def get_system_formation_actor() -> User:
    """Return the reserved system actor.

    This never selects another staff account. Automatic formation must fail
    closed when the migration-installed user is absent or can log in.
    """

    user = User.objects.filter(email__iexact=SYSTEM_FORMATION_ACTOR_EMAIL).first()
    if user is None or not _is_reserved_system_actor(user):
        raise SystemFormationActorUnavailable(
            "Automatic team selection requires the reserved system formation actor."
        )
    return user


def _is_reserved_system_actor(user: User) -> bool:
    return bool(
        user.is_active
        and user.is_staff
        and not user.has_usable_password()
        and user.email.lower() == SYSTEM_FORMATION_ACTOR_EMAIL
    )
