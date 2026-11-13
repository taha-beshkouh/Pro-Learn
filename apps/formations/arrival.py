"""Arrival process for one ProjectVersion.

Fills vacant Ready Check seats, then forms whole teams. It does not expire
Ready Checks and it does not run on a timer. The clock command is separate.
"""

import logging

from django.db import IntegrityError, transaction

from apps.formations.exceptions import (
    FormationAlreadyReady,
    InvalidFormationMembers,
    InvalidFormationReadiness,
    InvalidFormationStack,
    MemberHasActiveProjectRun,
    MemberHasUnresolvedFormation,
    ReadyCheckNotReplaceable,
)
from apps.formations.models import (
    ProjectReadiness,
    ReadyCheck,
    ReadyCheckStatus,
    TeamFormation,
)
from apps.formations.selectors import active_project_readiness_candidates
from apps.formations.services import (
    _locked_valid_formation_readinesses,
    create_team_formation,
    replace_ready_check_member,
)
from apps.formations.system_actor import get_system_formation_actor
from apps.profiles.models import RoleCode


logger = logging.getLogger(__name__)

# Not a waiting-time cap. A single arrival stops retrying one unchanged
# selection so a persistent service rejection cannot spin the request.
_IDENTICAL_CONFLICT_ATTEMPTS = 3

AUTOMATIC_ROLE_CODES = (
    RoleCode.BACKEND_DEVELOPER,
    RoleCode.FRONTEND_DEVELOPER,
    RoleCode.PRODUCT_DESIGNER,
)

VACANT_READY_CHECK_STATUSES = (
    ReadyCheckStatus.DECLINED,
    ReadyCheckStatus.EXPIRED,
)

_CONCURRENT_FORMATION_ERRORS = (
    InvalidFormationReadiness,
    MemberHasUnresolvedFormation,
    MemberHasActiveProjectRun,
    IntegrityError,
)

_INELIGIBLE_FORMATION_ERRORS = (
    InvalidFormationMembers,
    InvalidFormationStack,
)

_SEAT_NO_LONGER_VACANT = (
    ReadyCheck.DoesNotExist,
    TeamFormation.DoesNotExist,
    ReadyCheckNotReplaceable,
    FormationAlreadyReady,
)


def process_project_readiness_arrival(*, project_version_id) -> None:
    """Fill vacant seats on this version, then form as many full teams as possible."""

    actor = get_system_formation_actor()
    for seat in list(_vacant_seats(project_version_id)):
        _fill_one_vacant_seat(seat=seat, actor=actor)
    _form_new_teams(project_version_id=project_version_id, actor=actor)


def _vacant_seats(project_version_id):
    # FIFO: formation created_at, formation id, then role code.
    return (
        ReadyCheck.objects.select_related("formation", "role")
        .filter(
            is_current=True,
            status__in=VACANT_READY_CHECK_STATUSES,
            formation__project_version_id=project_version_id,
            formation__ready_confirmed_at__isnull=True,
        )
        .order_by("formation__created_at", "formation_id", "role__code", "id")
    )


def _oldest_candidate(
    *,
    project_version_id,
    role_id=None,
    role_code=None,
    exclude_user_id=None,
    exclude_readiness_ids=(),
):
    queryset = active_project_readiness_candidates(
        project_version_id=project_version_id
    )
    if role_id is not None:
        queryset = queryset.filter(role_id=role_id)
    if role_code is not None:
        queryset = queryset.filter(role__code=role_code)
    if exclude_user_id is not None:
        queryset = queryset.exclude(user_id=exclude_user_id)
    if exclude_readiness_ids:
        queryset = queryset.exclude(id__in=exclude_readiness_ids)
    # Equal created_at stays ordered by readiness id. No random tie-break.
    return queryset.order_by("created_at", "id").first()


def _fill_one_vacant_seat(*, seat, actor) -> None:
    skipped: set = set()
    strikes = 0
    while strikes < _IDENTICAL_CONFLICT_ATTEMPTS:
        readiness = _oldest_candidate(
            project_version_id=seat.formation.project_version_id,
            role_id=seat.role_id,
            exclude_user_id=seat.user_id,
            exclude_readiness_ids=skipped,
        )
        if readiness is None:
            return
        try:
            replace_ready_check_member(
                formation_id=seat.formation_id,
                ready_check_id=seat.id,
                replacement_readiness_id=readiness.id,
                proposed_by=actor,
            )
        except _SEAT_NO_LONGER_VACANT:
            return
        except _CONCURRENT_FORMATION_ERRORS:
            if not _seat_still_vacant(seat):
                return
            if _readiness_was_consumed(readiness.id):
                continue
            strikes += 1
        except _INELIGIBLE_FORMATION_ERRORS:
            skipped.add(readiness.id)
            strikes = 0
        else:
            return
    logger.warning(
        "Automatic seat fill stopped retrying ready check %s.",
        seat.id,
    )


def _form_new_teams(*, project_version_id, actor) -> None:
    skipped = {role_code: set() for role_code in AUTOMATIC_ROLE_CODES}
    strikes = 0
    while strikes < _IDENTICAL_CONFLICT_ATTEMPTS:
        selected = []
        for role_code in AUTOMATIC_ROLE_CODES:
            readiness = _oldest_candidate(
                project_version_id=project_version_id,
                role_code=role_code,
                exclude_readiness_ids=skipped[role_code],
            )
            if readiness is None:
                return
            selected.append(readiness)
        try:
            create_team_formation(
                created_by=actor,
                readiness_ids=[item.id for item in selected],
            )
        except _CONCURRENT_FORMATION_ERRORS:
            if _selected_still_oldest(
                project_version_id=project_version_id,
                selected=selected,
                skipped=skipped,
            ):
                strikes += 1
            else:
                strikes = 0
        except _INELIGIBLE_FORMATION_ERRORS:
            if _skip_ineligible(
                project_version_id=project_version_id,
                selected=selected,
                skipped=skipped,
            ):
                strikes = 0
            else:
                strikes += 1
        else:
            strikes = 0
            continue
    logger.warning(
        "Automatic team formation stopped retrying project version %s.",
        project_version_id,
    )


def _seat_still_vacant(seat) -> bool:
    try:
        seat.refresh_from_db()
    except ReadyCheck.DoesNotExist:
        return False
    if not seat.is_current or seat.status not in VACANT_READY_CHECK_STATUSES:
        return False
    try:
        confirmed_at = TeamFormation.objects.values_list(
            "ready_confirmed_at",
            flat=True,
        ).get(id=seat.formation_id)
    except TeamFormation.DoesNotExist:
        return False
    return confirmed_at is None


def _readiness_was_consumed(readiness_id) -> bool:
    return not ProjectReadiness.objects.filter(
        id=readiness_id,
        consumed_at__isnull=True,
    ).exists()


def _selected_still_oldest(*, project_version_id, selected, skipped) -> bool:
    for readiness in selected:
        oldest = _oldest_candidate(
            project_version_id=project_version_id,
            role_code=readiness.role.code,
            exclude_readiness_ids=skipped[readiness.role.code],
        )
        if oldest is None or oldest.id != readiness.id:
            return False
    return True


def _skip_ineligible(*, project_version_id, selected, skipped) -> bool:
    found = False
    for readiness in selected:
        if _readiness_is_ineligible(
            readiness_id=readiness.id,
            project_version_id=project_version_id,
        ):
            skipped[readiness.role.code].add(readiness.id)
            found = True
    return found


def _readiness_is_ineligible(*, readiness_id, project_version_id) -> bool:
    """Reuse the writer's stack and role checks without consuming the row."""

    try:
        with transaction.atomic():
            _locked_valid_formation_readinesses(
                readiness_ids=(readiness_id,),
                expected_count=1,
                expected_project_version_id=project_version_id,
            )
    except _INELIGIBLE_FORMATION_ERRORS:
        return True
    except _CONCURRENT_FORMATION_ERRORS:
        return False
    return False
