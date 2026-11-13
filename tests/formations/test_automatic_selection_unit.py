"""Behavior that can be checked without opening a database connection."""

import importlib
import inspect
from io import StringIO
from types import SimpleNamespace
from uuid import uuid4

from apps.formations.arrival import (
    AUTOMATIC_ROLE_CODES,
    _IDENTICAL_CONFLICT_ATTEMPTS,
    _fill_one_vacant_seat,
    process_project_readiness_arrival,
)
from apps.formations.exceptions import InvalidFormationReadiness
from apps.formations.management.commands.expire_ready_checks import Command
from apps.formations.models import ReadyCheckStatus
from apps.formations.services import create_team_formation, replace_ready_check_member
from apps.formations.system_actor import SYSTEM_FORMATION_ACTOR_EMAIL
from apps.profiles.models import RoleCode


def test_system_actor_migration_depends_on_formations_and_profiles():
    migration = importlib.import_module(
        "apps.formations.migrations.0015_system_formation_actor"
    )

    assert (
        "formations",
        "0014_review_decision_history",
    ) in migration.Migration.dependencies
    assert (
        "profiles",
        "0004_userprofile_github_username",
    ) in migration.Migration.dependencies
    assert migration.SYSTEM_FORMATION_ACTOR_EMAIL == SYSTEM_FORMATION_ACTOR_EMAIL
    assert SYSTEM_FORMATION_ACTOR_EMAIL == "system-formation@prolearn.invalid"


def test_formation_services_still_require_an_active_staff_actor():
    formation_source = inspect.getsource(create_team_formation)
    replacement_source = inspect.getsource(replace_ready_check_member)

    assert "if not created_by.is_active or not created_by.is_staff:" in formation_source
    assert "if not proposed_by.is_active or not proposed_by.is_staff:" in replacement_source
    assert "raise InvalidFormationMembers" in formation_source
    assert "raise InvalidFormationMembers" in replacement_source


def test_clock_help_tells_the_os_scheduler_to_run_every_five_minutes():
    assert "every 5 minutes" in Command.help
    assert "does not choose" in Command.help
    assert "does not start a team" in Command.help
    assert "every 5 minutes" in (Command.__doc__ or "")
    assert "Celery" in (Command.__doc__ or "")


def test_clock_command_expires_only_current_overdue_pending_checks(monkeypatch):
    captured = []

    class Query:
        def filter(self, **kwargs):
            captured.append(("filter", kwargs))
            return self

        def update(self, **kwargs):
            captured.append(("update", kwargs))
            return 1

        def create(self, **kwargs):
            raise AssertionError("The clock must not create a Ready Check.")

    monkeypatch.setattr(
        "apps.formations.management.commands.expire_ready_checks.ReadyCheck.objects",
        Query(),
    )
    command = Command()
    command.stdout = StringIO()
    command.handle()
    command.handle()

    assert [name for name, _ in captured] == ["filter", "update", "filter", "update"]
    for name, payload in captured:
        if name == "filter":
            assert payload["is_current"] is True
            assert payload["status"] == ReadyCheckStatus.PENDING
            assert "expires_at__lte" in payload
            assert ReadyCheckStatus.CONFIRMED not in payload.values()
        else:
            assert payload == {"status": ReadyCheckStatus.EXPIRED}


def test_arrival_fills_seats_before_forming_teams(monkeypatch):
    order = []
    monkeypatch.setattr(
        "apps.formations.arrival.get_system_formation_actor",
        lambda: object(),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._vacant_seats",
        lambda project_version_id: [object()],
    )
    monkeypatch.setattr(
        "apps.formations.arrival._fill_one_vacant_seat",
        lambda **kwargs: order.append("fill"),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._form_new_teams",
        lambda **kwargs: order.append("form"),
    )

    process_project_readiness_arrival(project_version_id=uuid4())

    assert order == ["fill", "form"]


def test_arrival_does_not_form_a_partial_team(monkeypatch):
    monkeypatch.setattr(
        "apps.formations.arrival.get_system_formation_actor",
        lambda: object(),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._vacant_seats",
        lambda project_version_id: [],
    )

    def oldest(*, role_code, **kwargs):
        if role_code == RoleCode.PRODUCT_DESIGNER:
            return None
        return SimpleNamespace(id=uuid4(), role=SimpleNamespace(code=role_code))

    def forbid_partial_team(**kwargs):
        raise AssertionError("partial team")

    monkeypatch.setattr("apps.formations.arrival._oldest_candidate", oldest)
    monkeypatch.setattr(
        "apps.formations.arrival.create_team_formation",
        forbid_partial_team,
    )

    process_project_readiness_arrival(project_version_id=uuid4())


def test_formation_conflict_is_retried_without_failing_the_caller(monkeypatch):
    members = {
        role_code: SimpleNamespace(id=uuid4(), role=SimpleNamespace(code=role_code))
        for role_code in AUTOMATIC_ROLE_CODES
    }
    state = {"creates": 0, "done": False}
    monkeypatch.setattr(
        "apps.formations.arrival.get_system_formation_actor",
        lambda: object(),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._vacant_seats",
        lambda project_version_id: [],
    )

    def oldest(*, role_code, **kwargs):
        if state["done"]:
            return None
        return members[role_code]

    def create(**kwargs):
        state["creates"] += 1
        if state["creates"] == 1:
            raise InvalidFormationReadiness
        state["done"] = True
        return SimpleNamespace()

    monkeypatch.setattr("apps.formations.arrival._oldest_candidate", oldest)
    monkeypatch.setattr("apps.formations.arrival.create_team_formation", create)
    monkeypatch.setattr(
        "apps.formations.arrival._selected_still_oldest",
        lambda **kwargs: True,
    )

    process_project_readiness_arrival(project_version_id=uuid4())

    assert state["creates"] == 2


def test_repeated_formation_conflicts_stop_without_raising(monkeypatch):
    members = {
        role_code: SimpleNamespace(id=uuid4(), role=SimpleNamespace(code=role_code))
        for role_code in AUTOMATIC_ROLE_CODES
    }
    state = {"creates": 0}
    monkeypatch.setattr(
        "apps.formations.arrival.get_system_formation_actor",
        lambda: object(),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._vacant_seats",
        lambda project_version_id: [],
    )
    monkeypatch.setattr(
        "apps.formations.arrival._oldest_candidate",
        lambda *, role_code, **kwargs: members[role_code],
    )

    def create(**kwargs):
        state["creates"] += 1
        raise InvalidFormationReadiness

    monkeypatch.setattr("apps.formations.arrival.create_team_formation", create)
    monkeypatch.setattr(
        "apps.formations.arrival._selected_still_oldest",
        lambda **kwargs: True,
    )

    process_project_readiness_arrival(project_version_id=uuid4())

    assert state["creates"] == _IDENTICAL_CONFLICT_ATTEMPTS


def test_seat_fill_retries_a_concurrently_rejected_readiness(monkeypatch):
    readiness = SimpleNamespace(id=uuid4())
    calls = {"n": 0}
    seat = SimpleNamespace(
        id=uuid4(),
        formation_id=uuid4(),
        user_id=uuid4(),
        role_id=uuid4(),
        formation=SimpleNamespace(project_version_id=uuid4()),
    )
    monkeypatch.setattr(
        "apps.formations.arrival._oldest_candidate",
        lambda **kwargs: readiness,
    )

    def replace(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise InvalidFormationReadiness
        return SimpleNamespace()

    monkeypatch.setattr("apps.formations.arrival.replace_ready_check_member", replace)
    monkeypatch.setattr(
        "apps.formations.arrival._seat_still_vacant",
        lambda seat: True,
    )
    monkeypatch.setattr(
        "apps.formations.arrival._readiness_was_consumed",
        lambda readiness_id: False,
    )

    _fill_one_vacant_seat(seat=seat, actor=object())

    assert calls["n"] == 2
