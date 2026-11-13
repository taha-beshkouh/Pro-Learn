"""PostgreSQL coverage for automatic arrival and the expiry clock.

Concurrent double formation of the same readiness is already covered by
test_concurrent_formations_cannot_consume_the_same_readinesses_twice.
"""

import importlib
from datetime import timedelta

import pytest
from django.apps import apps
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import User
from apps.formations.arrival import process_project_readiness_arrival
from apps.formations.exceptions import InvalidFormationReadiness
from apps.formations.models import (
    ProjectReadiness,
    ReadyCheck,
    ReadyCheckStatus,
    TeamFormation,
)
from apps.formations.services import (
    confirm_ready_check,
    create_project_readiness,
    create_team_formation,
    decline_ready_check,
    replace_ready_check_member,
)
from apps.formations.system_actor import (
    SYSTEM_FORMATION_ACTOR_EMAIL,
    SystemFormationActorUnavailable,
    get_system_formation_actor,
)
from apps.profiles.models import RoleCode, UserProfile
from apps.projects.models import ProjectVersion as CatalogProjectVersion


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.postgresql]

_ACTOR_MIGRATION = importlib.import_module(
    "apps.formations.migrations.0015_system_formation_actor"
)
create_system_formation_actor = _ACTOR_MIGRATION.create_system_formation_actor
remove_system_formation_actor = _ACTOR_MIGRATION.remove_system_formation_actor

READINESS_URL = "/api/v1/project-readiness/me/"
FORMATION_URL = "/api/v1/team-formations/"


@pytest.fixture
def system_formation_actor():
    create_system_formation_actor(apps, None)
    return get_system_formation_actor()


def confirmed_selection(*, user, project_version, technology_stack):
    return {
        "project_stack_selection": {
            "user_id": str(user.id),
            "project_version_id": str(project_version.id),
            "selected_stack_id": (
                str(technology_stack.id) if technology_stack is not None else None
            ),
        }
    }


def make_user(django_user_model, password, *, role, label):
    user = django_user_model.objects.create_user(
        email=f"auto-{label}@example.com",
        password=password,
    )
    github_username = None
    if role.code in {
        RoleCode.BACKEND_DEVELOPER,
        RoleCode.FRONTEND_DEVELOPER,
    }:
        github_username = f"auto{user.id.hex[:12]}"
    UserProfile.objects.create(
        user=user,
        selected_role=role,
        github_username=github_username,
    )
    return user


def make_readiness(
    *,
    django_user_model,
    password,
    formation_catalog,
    project_version,
    role_code,
    label,
    created_at=None,
):
    role = formation_catalog["roles"][role_code]
    stack = None
    if role_code == RoleCode.BACKEND_DEVELOPER:
        stack = formation_catalog["stacks"]["django-drf"]
    elif role_code == RoleCode.FRONTEND_DEVELOPER:
        stack = formation_catalog["stacks"]["react-typescript-vite"]
    user = make_user(
        django_user_model,
        password,
        role=role,
        label=label,
    )
    readiness = ProjectReadiness.objects.create(
        user=user,
        role=role,
        project_version=project_version,
        technology_stack=stack,
    )
    if created_at is not None:
        ProjectReadiness.objects.filter(id=readiness.id).update(created_at=created_at)
        readiness.refresh_from_db()
    return readiness


def make_trio(
    django_user_model,
    password,
    formation_catalog,
    project_version,
    *,
    label,
    created_at=None,
):
    return [
        make_readiness(
            django_user_model=django_user_model,
            password=password,
            formation_catalog=formation_catalog,
            project_version=project_version,
            role_code=role_code,
            label=f"{label}-{role_code.lower()}",
            created_at=created_at,
        )
        for role_code in (
            RoleCode.BACKEND_DEVELOPER,
            RoleCode.FRONTEND_DEVELOPER,
            RoleCode.PRODUCT_DESIGNER,
        )
    ]


def current_user_ids(formation):
    return {
        check.role.code: check.user_id
        for check in formation.ready_checks.filter(is_current=True).select_related(
            "role"
        )
    }


def test_system_formation_actor_is_staff_and_cannot_log_in(
    facilitator,
    system_formation_actor,
):
    actor = get_system_formation_actor()

    assert actor.id == system_formation_actor.id
    assert actor.id != facilitator.id
    assert actor.email == SYSTEM_FORMATION_ACTOR_EMAIL
    assert actor.is_staff is True
    assert actor.is_active is True
    assert actor.is_superuser is False
    assert actor.has_usable_password() is False
    profile = actor.profile
    assert profile.selected_role_id is None
    assert not profile.github_username
    assert profile.display_name == ""
    assert profile.skills.exists() is False
    assert profile.links.exists() is False
    assert User.objects.filter(email__iexact=SYSTEM_FORMATION_ACTOR_EMAIL).count() == 1


def test_missing_system_actor_is_not_replaced_by_human_staff(facilitator):
    User.objects.filter(email__iexact=SYSTEM_FORMATION_ACTOR_EMAIL).delete()

    with pytest.raises(SystemFormationActorUnavailable):
        get_system_formation_actor()

    assert facilitator.is_staff is True


def test_system_actor_migration_is_idempotent_and_reverse_deletes_when_unused():
    create_system_formation_actor(apps, None)
    create_system_formation_actor(apps, None)
    actor = User.objects.get(email=SYSTEM_FORMATION_ACTOR_EMAIL)

    remove_system_formation_actor(apps, None)

    assert User.objects.filter(id=actor.id).exists() is False
    assert UserProfile.objects.filter(user_id=actor.id).exists() is False


def test_reverse_keeps_the_actor_when_a_formation_references_it(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    readinesses = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="reverse-referenced",
    )
    formation = create_team_formation(
        created_by=system_formation_actor,
        readiness_ids=[item.id for item in readinesses],
    )

    remove_system_formation_actor(apps, None)

    assert User.objects.filter(id=system_formation_actor.id).exists() is True
    formation.refresh_from_db()
    assert formation.created_by_id == system_formation_actor.id


def test_staff_manual_post_still_uses_the_human_staff_actor(
    api_client,
    facilitator,
    proposed_members,
    system_formation_actor,
):
    api_client.force_login(facilitator)

    response = api_client.post(
        FORMATION_URL,
        {"readiness_ids": [str(item.id) for item in proposed_members]},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["created_by"]["id"] == str(facilitator.id)
    assert response.data["created_by"]["id"] != str(system_formation_actor.id)
    formation = TeamFormation.objects.get(id=response.data["id"])
    assert formation.created_by_id == facilitator.id
    assert set(formation.ready_checks.values_list("proposed_by_id", flat=True)) == {
        facilitator.id
    }


def test_arrival_forms_one_team_from_the_oldest_readiness_of_each_role(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    older = timezone.now() - timedelta(hours=3)
    newer = older + timedelta(hours=1)
    first = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="oldest-first",
        created_at=older,
    )
    extra_backend = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="oldest-extra-backend",
        created_at=newer,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert TeamFormation.objects.count() == 1
    formation = TeamFormation.objects.get()
    assert formation.created_by_id == system_formation_actor.id
    assert current_user_ids(formation) == {
        item.role.code: item.user_id for item in first
    }
    extra_backend.refresh_from_db()
    assert extra_backend.consumed_at is None
    assert ProjectReadiness.objects.filter(id=extra_backend.id).count() == 1


def test_equal_created_at_keeps_both_rows_and_orders_them_by_id(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    stamp = timezone.now() - timedelta(hours=2)
    frontend = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.FRONTEND_DEVELOPER,
        label="tie-frontend",
        created_at=stamp,
    )
    designer = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.PRODUCT_DESIGNER,
        label="tie-designer",
        created_at=stamp,
    )
    backends = [
        make_readiness(
            django_user_model=django_user_model,
            password=password,
            formation_catalog=formation_catalog,
            project_version=helpdesk_version,
            role_code=RoleCode.BACKEND_DEVELOPER,
            label=f"tie-backend-{index}",
            created_at=stamp,
        )
        for index in (1, 2)
    ]
    chosen_id = (
        ProjectReadiness.objects.filter(id__in=[item.id for item in backends])
        .order_by("created_at", "id")
        .values_list("id", flat=True)
        .first()
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert ProjectReadiness.objects.filter(id__in=[item.id for item in backends]).count() == 2
    formation = TeamFormation.objects.get()
    assert current_user_ids(formation)[RoleCode.BACKEND_DEVELOPER] == (
        ProjectReadiness.objects.get(id=chosen_id).user_id
    )
    assert current_user_ids(formation)[RoleCode.FRONTEND_DEVELOPER] == frontend.user_id
    assert current_user_ids(formation)[RoleCode.PRODUCT_DESIGNER] == designer.user_id
    waiting = ProjectReadiness.objects.get(
        id__in=[item.id for item in backends],
        consumed_at__isnull=True,
    )
    assert waiting.id != chosen_id


def test_a_role_with_no_candidate_forms_nothing(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="missing-designer-backend",
    )
    make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.FRONTEND_DEVELOPER,
        label="missing-designer-frontend",
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert TeamFormation.objects.exists() is False
    assert ReadyCheck.objects.exists() is False
    assert ProjectReadiness.objects.filter(consumed_at__isnull=False).exists() is False


def test_two_complete_generations_form_two_teams_oldest_first(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    older = timezone.now() - timedelta(hours=4)
    newer = older + timedelta(hours=1)
    first = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="generation-old",
        created_at=older,
    )
    second = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="generation-new",
        created_at=newer,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert TeamFormation.objects.count() == 2
    teams = {
        current_user_ids(formation)[RoleCode.BACKEND_DEVELOPER]: current_user_ids(
            formation
        )
        for formation in TeamFormation.objects.all()
    }
    assert teams[first[0].user_id] == {item.role.code: item.user_id for item in first}
    assert teams[second[0].user_id] == {
        item.role.code: item.user_id for item in second
    }
    assert ProjectReadiness.objects.filter(consumed_at__isnull=True).exists() is False


def test_arrival_ignores_readiness_from_another_project_version(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="version-local",
    )
    other_version = CatalogProjectVersion.objects.create(
        project_template=formation_catalog["project_template"],
        version_number=3,
        duration_weeks=6,
        sprint_count=6,
        published_at=timezone.now(),
    )
    other = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=other_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="other-version-backend",
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    other.refresh_from_db()
    assert other.consumed_at is None
    assert TeamFormation.objects.filter(project_version=other_version).exists() is False
    assert TeamFormation.objects.filter(project_version=helpdesk_version).count() == 1


@pytest.mark.parametrize("vacate_by", ["decline", "expire"])
def test_vacant_seat_is_filled_before_a_new_team_is_formed(
    vacate_by,
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    seated = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label=f"vacant-{vacate_by}-seated",
    )
    formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in seated],
        now=timezone.now() - timedelta(hours=2),
    )
    backend_seat = formation.ready_checks.get(
        role__code=RoleCode.BACKEND_DEVELOPER,
        is_current=True,
    )
    if vacate_by == "decline":
        decline_ready_check(ready_check_id=backend_seat.id, user=backend_seat.user)
    else:
        backend_seat.status = ReadyCheckStatus.EXPIRED
        backend_seat.save(update_fields=["status"])
    early = timezone.now() - timedelta(hours=2)
    late = timezone.now() - timedelta(hours=1)
    replacement = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label=f"vacant-{vacate_by}-replacement",
        created_at=early,
    )
    later_backend = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label=f"vacant-{vacate_by}-later-backend",
        created_at=late,
    )
    later_frontend = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.FRONTEND_DEVELOPER,
        label=f"vacant-{vacate_by}-later-frontend",
        created_at=late,
    )
    later_designer = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.PRODUCT_DESIGNER,
        label=f"vacant-{vacate_by}-later-designer",
        created_at=late,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    backend_seat.refresh_from_db()
    assert backend_seat.is_current is False
    assert backend_seat.status == (
        ReadyCheckStatus.DECLINED if vacate_by == "decline" else ReadyCheckStatus.EXPIRED
    )
    assert current_user_ids(formation)[RoleCode.BACKEND_DEVELOPER] == replacement.user_id
    replacement_check = formation.ready_checks.get(
        user_id=replacement.user_id,
        is_current=True,
    )
    assert replacement_check.proposed_by_id == system_formation_actor.id
    assert replacement_check.status == ReadyCheckStatus.PENDING
    new_formation = TeamFormation.objects.exclude(id=formation.id).get()
    assert new_formation.created_by_id == system_formation_actor.id
    assert current_user_ids(new_formation) == {
        RoleCode.BACKEND_DEVELOPER: later_backend.user_id,
        RoleCode.FRONTEND_DEVELOPER: later_frontend.user_id,
        RoleCode.PRODUCT_DESIGNER: later_designer.user_id,
    }
    assert formation.ready_checks.filter(is_current=True).count() == 3


def test_occupant_is_not_placed_back_into_the_same_seat(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    seated = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="occupant-seated",
    )
    formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in seated],
    )
    seat = formation.ready_checks.get(
        role__code=RoleCode.BACKEND_DEVELOPER,
        is_current=True,
    )
    decline_ready_check(ready_check_id=seat.id, user=seat.user)
    occupant_readiness = ProjectReadiness.objects.create(
        user=seat.user,
        role=seat.role,
        project_version=helpdesk_version,
        technology_stack=seat.technology_stack,
    )
    # The occupant's new request is older than the other candidate. It still
    # must not go back into the seat they just left.
    older = timezone.now() - timedelta(hours=2)
    newer = timezone.now() - timedelta(minutes=5)
    ProjectReadiness.objects.filter(id=occupant_readiness.id).update(created_at=older)
    other = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="occupant-other",
        created_at=newer,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    seat.refresh_from_db()
    assert seat.is_current is False
    assert current_user_ids(formation)[RoleCode.BACKEND_DEVELOPER] == other.user_id
    occupant_readiness.refresh_from_db()
    assert occupant_readiness.consumed_at is None
    assert TeamFormation.objects.count() == 1


def test_occupant_can_join_a_new_team_without_reclaiming_the_old_seat(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    seated = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="rejoin-seated",
    )
    formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in seated],
    )
    seat = formation.ready_checks.get(
        role__code=RoleCode.BACKEND_DEVELOPER,
        is_current=True,
    )
    decline_ready_check(ready_check_id=seat.id, user=seat.user)
    occupant_readiness = ProjectReadiness.objects.create(
        user=seat.user,
        role=seat.role,
        project_version=helpdesk_version,
        technology_stack=seat.technology_stack,
    )
    frontend = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.FRONTEND_DEVELOPER,
        label="rejoin-frontend",
    )
    designer = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.PRODUCT_DESIGNER,
        label="rejoin-designer",
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    seat.refresh_from_db()
    assert seat.is_current is True
    assert seat.status == ReadyCheckStatus.DECLINED
    assert seat.user_id == occupant_readiness.user_id
    new_formation = TeamFormation.objects.exclude(id=formation.id).get()
    assert current_user_ids(new_formation)[RoleCode.BACKEND_DEVELOPER] == (
        occupant_readiness.user_id
    )
    assert current_user_ids(new_formation)[RoleCode.FRONTEND_DEVELOPER] == (
        frontend.user_id
    )
    assert current_user_ids(new_formation)[RoleCode.PRODUCT_DESIGNER] == designer.user_id
    occupant_readiness.refresh_from_db()
    assert occupant_readiness.consumed_at is not None


def test_decline_does_not_replace_the_seat(
    django_user_model,
    password,
    formation,
    backend_user,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    waiting = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="decline-waiting",
    )
    seat = formation.ready_checks.get(user=backend_user, is_current=True)
    ready_check_count = ReadyCheck.objects.count()

    declined = decline_ready_check(ready_check_id=seat.id, user=backend_user)

    declined.refresh_from_db()
    waiting.refresh_from_db()
    assert declined.status == ReadyCheckStatus.DECLINED
    assert declined.is_current is True
    assert declined.user_id == backend_user.id
    assert waiting.consumed_at is None
    assert ReadyCheck.objects.count() == ready_check_count
    assert formation.ready_checks.filter(is_current=True).count() == 3
    assert TeamFormation.objects.count() == 1


def test_clock_expires_overdue_pending_checks_without_creating_rows(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
):
    overdue = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="clock-overdue",
    )
    fresh = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="clock-fresh",
    )
    overdue_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in overdue],
        now=timezone.now() - timedelta(hours=49),
    )
    fresh_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in fresh],
    )
    ready_check_count = ReadyCheck.objects.count()
    formation_count = TeamFormation.objects.count()

    call_command("expire_ready_checks")
    call_command("expire_ready_checks")

    assert ReadyCheck.objects.count() == ready_check_count
    assert TeamFormation.objects.count() == formation_count
    overdue_checks = list(overdue_formation.ready_checks.all())
    assert overdue_checks
    assert {check.status for check in overdue_checks} == {ReadyCheckStatus.EXPIRED}
    assert {check.is_current for check in overdue_checks} == {True}
    assert {check.responded_at for check in overdue_checks} == {None}
    fresh_checks = list(fresh_formation.ready_checks.all())
    assert {check.status for check in fresh_checks} == {ReadyCheckStatus.PENDING}
    assert {check.is_current for check in fresh_checks} == {True}


def test_clock_leaves_confirmed_checks_unchanged(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
):
    started = timezone.now() - timedelta(hours=49)
    confirmed_members = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="clock-confirmed",
    )
    pending_members = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="clock-pending-sibling",
    )
    confirmed_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in confirmed_members],
        now=started,
    )
    pending_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in pending_members],
        now=started,
    )
    confirmed_at = started + timedelta(hours=1)
    for ready_check in confirmed_formation.ready_checks.order_by("id"):
        confirm_ready_check(
            ready_check_id=ready_check.id,
            user=ready_check.user,
            now=confirmed_at,
        )
    ready_check_count = ReadyCheck.objects.count()

    call_command("expire_ready_checks")

    assert ReadyCheck.objects.count() == ready_check_count
    confirmed_formation.refresh_from_db()
    assert confirmed_formation.ready_confirmed_at is not None
    confirmed_checks = list(confirmed_formation.ready_checks.filter(is_current=True))
    assert {check.status for check in confirmed_checks} == {ReadyCheckStatus.CONFIRMED}
    assert {check.is_current for check in confirmed_checks} == {True}
    pending_checks = list(pending_formation.ready_checks.filter(is_current=True))
    assert {check.status for check in pending_checks} == {ReadyCheckStatus.EXPIRED}
    assert {check.is_current for check in pending_checks} == {True}


def test_concurrent_formation_rejection_does_not_stop_arrival(
    django_user_model,
    password,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
    monkeypatch,
):
    members = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="conflict-team",
    )
    calls = {"n": 0}
    real_create = create_team_formation

    def wrapped(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise InvalidFormationReadiness
        return real_create(**kwargs)

    monkeypatch.setattr("apps.formations.arrival.create_team_formation", wrapped)

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert calls["n"] == 2
    assert TeamFormation.objects.count() == 1
    assert ProjectReadiness.objects.filter(
        id__in=[item.id for item in members],
        consumed_at__isnull=False,
    ).count() == 3


def test_concurrent_replacement_rejection_does_not_stop_arrival(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
    monkeypatch,
):
    seated = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="conflict-seat",
    )
    formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in seated],
    )
    seat = formation.ready_checks.get(
        role__code=RoleCode.BACKEND_DEVELOPER,
        is_current=True,
    )
    decline_ready_check(ready_check_id=seat.id, user=seat.user)
    replacement = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="conflict-replacement",
    )
    calls = {"n": 0}
    real_replace = replace_ready_check_member

    def wrapped(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise InvalidFormationReadiness
        return real_replace(**kwargs)

    monkeypatch.setattr(
        "apps.formations.arrival.replace_ready_check_member",
        wrapped,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert calls["n"] == 2
    assert current_user_ids(formation)[RoleCode.BACKEND_DEVELOPER] == replacement.user_id
    replacement.refresh_from_db()
    assert replacement.consumed_at is not None


def test_readiness_remains_saved_when_arrival_fails(
    designer_user,
    helpdesk_version,
    monkeypatch,
):
    def explode(*, project_version_id):
        raise RuntimeError("arrival failed")

    monkeypatch.setattr(
        "apps.formations.services._run_readiness_arrival",
        explode,
    )

    with pytest.raises(RuntimeError, match="arrival failed"):
        create_project_readiness(
            user=designer_user,
            session=confirmed_selection(
                user=designer_user,
                project_version=helpdesk_version,
                technology_stack=None,
            ),
        )

    saved = ProjectReadiness.objects.get(user=designer_user)
    assert saved.consumed_at is None
    assert saved.project_version_id == helpdesk_version.id
    assert TeamFormation.objects.exists() is False


def test_participant_post_stays_201_when_arrival_forms_a_team(
    api_client,
    django_user_model,
    password,
    designer_user,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="post-backend",
    )
    make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.FRONTEND_DEVELOPER,
        label="post-frontend",
    )
    api_client.force_login(designer_user)
    session = api_client.session
    session.update(
        confirmed_selection(
            user=designer_user,
            project_version=helpdesk_version,
            technology_stack=None,
        )
    )
    session.save()

    response = api_client.post(READINESS_URL, {}, format="json")

    assert response.status_code == 201
    assert response.data["consumed_at"] is None
    assert response.data["user"]["id"] == str(designer_user.id)
    saved = ProjectReadiness.objects.get(user=designer_user)
    assert saved.consumed_at is not None
    formation = TeamFormation.objects.get()
    assert formation.created_by_id == system_formation_actor.id
    assert current_user_ids(formation)[RoleCode.PRODUCT_DESIGNER] == designer_user.id


def test_fifo_vacant_seats_receive_the_oldest_same_role_candidate(
    django_user_model,
    password,
    facilitator,
    formation_catalog,
    helpdesk_version,
    system_formation_actor,
):
    older_members = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="fifo-older-team",
    )
    newer_members = make_trio(
        django_user_model,
        password,
        formation_catalog,
        helpdesk_version,
        label="fifo-newer-team",
    )
    older_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in older_members],
        now=timezone.now() - timedelta(days=2),
    )
    newer_formation = create_team_formation(
        created_by=facilitator,
        readiness_ids=[item.id for item in newer_members],
        now=timezone.now() - timedelta(days=1),
    )
    for formation in (older_formation, newer_formation):
        seat = formation.ready_checks.get(
            role__code=RoleCode.BACKEND_DEVELOPER,
            is_current=True,
        )
        decline_ready_check(
            ready_check_id=seat.id,
            user=seat.user,
            now=seat.started_at + timedelta(minutes=1),
        )
    early = timezone.now() - timedelta(hours=3)
    late = timezone.now() - timedelta(hours=1)
    early_replacement = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="fifo-early",
        created_at=early,
    )
    late_replacement = make_readiness(
        django_user_model=django_user_model,
        password=password,
        formation_catalog=formation_catalog,
        project_version=helpdesk_version,
        role_code=RoleCode.BACKEND_DEVELOPER,
        label="fifo-late",
        created_at=late,
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    assert (
        current_user_ids(older_formation)[RoleCode.BACKEND_DEVELOPER]
        == early_replacement.user_id
    )
    assert (
        current_user_ids(newer_formation)[RoleCode.BACKEND_DEVELOPER]
        == late_replacement.user_id
    )
