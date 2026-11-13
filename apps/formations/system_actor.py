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
    # #region agent log
    try:
        import json, time
        with open(r"d:\TAHA\pro--learn\.cursor\debug-7c1acd.log", "a", encoding="utf-8") as _log:
            _log.write(json.dumps({"sessionId": "7c1acd", "timestamp": int(time.time() * 1000), "location": "system_actor.py:get_system_formation_actor", "message": "system actor lookup", "hypothesisId": "B", "data": {"found": user is not None, "userCount": User.objects.count(), "isStaff": bool(user and user.is_staff), "usablePassword": bool(user and user.has_usable_password()), "reserved": bool(user and _is_reserved_system_actor(user))}}) + "\n")
    except Exception:
        pass
    # #endregion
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
