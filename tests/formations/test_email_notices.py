"""PostgreSQL coverage for the email-notice outbox.

WRITTEN - MANUAL POSTGRESQL VALIDATION REQUIRED

These tests use the real formation services, row locks, and the outbox table.
Do not treat them as executed until they have been run against PostgreSQL.
"""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.formations.arrival import process_project_readiness_arrival
from apps.formations.models import (
    EmailNotice,
    NoticeDeliveryStatus,
    NoticeEventType,
    ProjectReadiness,
    ProjectRun,
    ReadyCheck,
    ReadyCheckStatus,
    TeamFormation,
)
from apps.formations.notice_delivery import (
    ProviderResult,
    ProviderResultKind,
    deliver_one_notice,
    notice_delivery_config,
)
from apps.formations.services import (
    confirm_ready_check,
    create_team_formation,
    decline_ready_check,
    replace_ready_check_member,
)

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.postgresql]


def _configure(monkeypatch):
    calls = []

    def post(*, config, idempotency_key, payload):
        calls.append(
            {
                "idempotency_key": idempotency_key,
                "payload": payload,
                "from_address": config.from_address,
                "site_url": config.site_url,
            }
        )
        return ProviderResult(kind=ProviderResultKind.ACCEPTED)

    monkeypatch.setattr("apps.formations.notice_delivery.post_resend_email", post)
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("NOTICE_FROM_ADDRESS", "notices@example.com")
    monkeypatch.setenv("NOTICE_SITE_URL", "https://example.test")
    return calls


def _seat(facilitator, proposed_members, now=None):
    return create_team_formation(
        created_by=facilitator,
        readiness_ids=[readiness.id for readiness in proposed_members],
        now=now,
    )


def test_create_team_formation_inserts_one_seated_notice_per_ready_check(
    facilitator,
    proposed_members,
    helpdesk_version,
):
    before_formations = TeamFormation.objects.count()
    formation = _seat(facilitator, proposed_members)
    checks = list(formation.ready_checks.select_related("user", "role"))
    notices = list(
        EmailNotice.objects.filter(
            event_type=NoticeEventType.READY_CHECK_SEATED,
            ready_check__formation=formation,
        )
    )

    assert TeamFormation.objects.count() == before_formations + 1
    assert len(checks) == 3
    assert len(notices) == 3
    by_ready_check = {notice.ready_check_id: notice for notice in notices}
    assert set(by_ready_check) == {check.id for check in checks}
    for check in checks:
        notice = by_ready_check[check.id]
        assert notice.business_event_key == f"ready_check_seated:{check.id}"
        assert notice.provider_idempotency_key != notice.business_event_key
        assert notice.fencing_token is None
        assert notice.status == NoticeDeliveryStatus.PENDING
        assert notice.user_id == check.user_id
        assert notice.project_run_id is None
        assert notice.retained_provider_idempotency_keys == []
        assert notice.payload == {
            "event_type": "ready_check_seated",
            "ready_check_id": str(check.id),
            "user_id": str(check.user_id),
            "registration_email": check.user.email,
            "role_code": check.role.code,
            "project_name": "Helpdesk Lite",
            "started_at": check.started_at.isoformat(),
            "expires_at": check.expires_at.isoformat(),
            "path": "/ready-check",
        }
        encoded = json.dumps(notice.payload)
        assert "https://" not in encoded
        assert "http://" not in encoded
        assert helpdesk_version.project_template.name == "Helpdesk Lite"


def test_seated_notice_insert_is_in_the_formation_transaction(
    monkeypatch,
    facilitator,
    proposed_members,
):
    before_formations = TeamFormation.objects.count()
    before_checks = ReadyCheck.objects.count()
    before_notices = EmailNotice.objects.count()

    def boom(**kwargs):
        raise RuntimeError("notice insert failed")

    monkeypatch.setattr(
        "apps.formations.services.record_ready_check_seated_notices",
        boom,
    )

    with pytest.raises(RuntimeError, match="notice insert failed"):
        _seat(facilitator, proposed_members)

    assert TeamFormation.objects.count() == before_formations
    assert ReadyCheck.objects.count() == before_checks
    assert EmailNotice.objects.count() == before_notices


def test_replace_inserts_one_seated_notice_for_the_new_ready_check_only(
    formation,
    facilitator,
    replacement_backend_user,
    frontend_user,
    designer_user,
    django_stack,
):
    backend = formation.ready_checks.get(role__code="BACKEND_DEVELOPER", is_current=True)
    decline_ready_check(ready_check_id=backend.id, user=backend.user)
    before_keys = set(EmailNotice.objects.values_list("business_event_key", flat=True))
    readiness = ProjectReadiness.objects.create(
        user=replacement_backend_user,
        role=backend.role,
        project_version=formation.project_version,
        technology_stack=django_stack,
    )

    replacement = replace_ready_check_member(
        formation_id=formation.id,
        ready_check_id=backend.id,
        replacement_readiness_id=readiness.id,
        proposed_by=facilitator,
    )

    created = list(EmailNotice.objects.exclude(business_event_key__in=before_keys))
    assert len(created) == 1
    notice = created[0]
    assert notice.event_type == NoticeEventType.READY_CHECK_SEATED
    assert notice.ready_check_id == replacement.id
    assert notice.user_id == replacement_backend_user.id
    assert notice.payload["registration_email"] == replacement_backend_user.email
    assert notice.payload["path"] == "/ready-check"
    assert (
        EmailNotice.objects.filter(
            user=frontend_user,
            event_type=NoticeEventType.READY_CHECK_SEATED,
        ).count()
        == 1
    )
    assert (
        EmailNotice.objects.filter(
            user=designer_user,
            event_type=NoticeEventType.READY_CHECK_SEATED,
        ).count()
        == 1
    )
    assert not EmailNotice.objects.exclude(
        event_type__in=[
            NoticeEventType.READY_CHECK_SEATED,
            NoticeEventType.PROJECT_STARTED,
        ]
    ).exists()


def test_project_start_notices_go_to_the_three_current_members_only(
    formation,
    backend_user,
    frontend_user,
    designer_user,
    replacement_backend_user,
    django_stack,
    facilitator,
):
    original = formation.ready_checks.get(user=backend_user, is_current=True)
    for check in formation.ready_checks.exclude(id=original.id).order_by("id"):
        confirm_ready_check(ready_check_id=check.id, user=check.user)
    decline_ready_check(ready_check_id=original.id, user=backend_user)
    readiness = ProjectReadiness.objects.create(
        user=replacement_backend_user,
        role=original.role,
        project_version=formation.project_version,
        technology_stack=django_stack,
    )
    replacement = replace_ready_check_member(
        formation_id=formation.id,
        ready_check_id=original.id,
        replacement_readiness_id=readiness.id,
        proposed_by=facilitator,
    )
    confirm_ready_check(
        ready_check_id=replacement.id,
        user=replacement_backend_user,
    )

    run = ProjectRun.objects.get(team__formation=formation)
    started = list(EmailNotice.objects.filter(event_type=NoticeEventType.PROJECT_STARTED))
    assert len(started) == 3
    assert {notice.user_id for notice in started} == {
        frontend_user.id,
        designer_user.id,
        replacement_backend_user.id,
    }
    assert all(notice.project_run_id == run.id for notice in started)
    assert all(notice.business_event_key == f"project_started:{run.id}:{notice.user_id}" for notice in started)
    assert all(notice.payload["registration_email"] == notice.user.email for notice in started)
    assert all("path" not in notice.payload for notice in started)
    assert all(notice.payload["project_name"] == "Helpdesk Lite" for notice in started)
    assert not EmailNotice.objects.filter(
        event_type=NoticeEventType.PROJECT_STARTED,
        user=backend_user,
    ).exists()
    assert EmailNotice.objects.filter(
        event_type=NoticeEventType.READY_CHECK_SEATED,
        user=backend_user,
    ).count() == 1


def test_project_start_notice_rolls_back_with_the_project_run(monkeypatch, formation):
    checks = list(formation.ready_checks.order_by("id"))
    for check in checks[:2]:
        confirm_ready_check(ready_check_id=check.id, user=check.user)

    def boom(**kwargs):
        raise RuntimeError("project notice failed")

    monkeypatch.setattr(
        "apps.formations.services.record_project_started_notices",
        boom,
    )
    with pytest.raises(RuntimeError, match="project notice failed"):
        confirm_ready_check(ready_check_id=checks[2].id, user=checks[2].user)

    assert not ProjectRun.objects.filter(team__formation=formation).exists()
    assert not EmailNotice.objects.filter(
        event_type=NoticeEventType.PROJECT_STARTED
    ).exists()
    checks[2].refresh_from_db()
    assert checks[2].status == ReadyCheckStatus.PENDING


def test_declined_seated_notice_is_cancelled_and_not_sent(monkeypatch, formation):
    calls = _configure(monkeypatch)
    check = formation.ready_checks.get(role__code="BACKEND_DEVELOPER", is_current=True)
    notice = EmailNotice.objects.get(ready_check=check)
    decline_ready_check(ready_check_id=check.id, user=check.user)

    outcome = deliver_one_notice(
        notice_id=notice.id,
        now=timezone.now(),
        config=notice_delivery_config(),
    )

    notice.refresh_from_db()
    assert outcome == "cancelled"
    assert notice.status == NoticeDeliveryStatus.CANCELLED
    assert calls == []


def test_expired_seated_notice_is_cancelled_and_not_sent(monkeypatch, formation):
    calls = _configure(monkeypatch)
    check = formation.ready_checks.get(role__code="FRONTEND_DEVELOPER", is_current=True)
    ReadyCheck.objects.filter(pk=check.pk).update(status=ReadyCheckStatus.EXPIRED)
    notice = EmailNotice.objects.get(ready_check=check)
    expires_at = check.expires_at

    outcome = deliver_one_notice(
        notice_id=notice.id,
        now=timezone.now(),
        config=notice_delivery_config(),
    )

    check.refresh_from_db()
    notice.refresh_from_db()
    assert outcome == "cancelled"
    assert notice.status == NoticeDeliveryStatus.CANCELLED
    assert check.expires_at == expires_at
    assert calls == []


def test_replaced_ready_check_notice_is_cancelled_and_not_sent(
    monkeypatch,
    formation,
    facilitator,
    replacement_backend_user,
    django_stack,
):
    calls = _configure(monkeypatch)
    current = formation.ready_checks.get(role__code="BACKEND_DEVELOPER", is_current=True)
    old_notice = EmailNotice.objects.get(ready_check=current)
    decline_ready_check(ready_check_id=current.id, user=current.user)
    readiness = ProjectReadiness.objects.create(
        user=replacement_backend_user,
        role=current.role,
        project_version=formation.project_version,
        technology_stack=django_stack,
    )
    replace_ready_check_member(
        formation_id=formation.id,
        ready_check_id=current.id,
        replacement_readiness_id=readiness.id,
        proposed_by=facilitator,
    )
    current.refresh_from_db()
    assert current.is_current is False

    outcome = deliver_one_notice(
        notice_id=old_notice.id,
        now=timezone.now(),
        config=notice_delivery_config(),
    )

    old_notice.refresh_from_db()
    assert outcome == "cancelled"
    assert old_notice.status == NoticeDeliveryStatus.CANCELLED
    assert calls == []


def test_seated_notice_past_expires_at_is_cancelled_without_moving_the_deadline(
    monkeypatch,
    facilitator,
    proposed_members,
):
    calls = _configure(monkeypatch)
    started_at = timezone.now() - timedelta(hours=49)
    formation = _seat(facilitator, proposed_members, now=started_at)
    check = formation.ready_checks.get(
        role__code="BACKEND_DEVELOPER",
        is_current=True,
        status=ReadyCheckStatus.PENDING,
    )
    notice = EmailNotice.objects.get(ready_check=check)
    assert timezone.now() >= check.expires_at
    expires_at = check.expires_at
    started = check.started_at

    outcome = deliver_one_notice(
        notice_id=notice.id,
        now=timezone.now(),
        config=notice_delivery_config(),
    )

    check.refresh_from_db()
    notice.refresh_from_db()
    assert outcome == "cancelled"
    assert notice.status == NoticeDeliveryStatus.CANCELLED
    assert check.status == ReadyCheckStatus.PENDING
    assert check.started_at == started
    assert check.expires_at == expires_at
    assert calls == []


def test_project_start_notice_is_sent_after_the_ready_check_deadline(
    monkeypatch,
    facilitator,
    proposed_members,
):
    calls = _configure(monkeypatch)
    started_at = timezone.now() - timedelta(hours=49)
    formation = _seat(facilitator, proposed_members, now=started_at)
    confirmed_at = started_at + timedelta(hours=1)
    for check in formation.ready_checks.order_by("id"):
        confirm_ready_check(
            ready_check_id=check.id,
            user=check.user,
            now=confirmed_at,
        )
    notices = list(EmailNotice.objects.filter(event_type=NoticeEventType.PROJECT_STARTED))
    assert len(notices) == 3
    stored = {notice.id: notice.payload for notice in notices}
    keys = {notice.id: notice.provider_idempotency_key for notice in notices}

    for notice in notices:
        outcome = deliver_one_notice(
            notice_id=notice.id,
            now=timezone.now(),
            config=notice_delivery_config(),
        )
        assert outcome == "accepted"

    assert len(calls) == 3
    assert sorted(json.dumps(call["payload"], sort_keys=True) for call in calls) == sorted(
        json.dumps(payload, sort_keys=True) for payload in stored.values()
    )
    assert {call["idempotency_key"] for call in calls} == set(keys.values())
    for notice in notices:
        notice.refresh_from_db()
        assert notice.status == NoticeDeliveryStatus.ACCEPTED
        assert notice.payload == stored[notice.id]
        assert notice.provider_idempotency_key == keys[notice.id]


def test_empty_seat_does_not_create_a_waiting_notice(
    formation, helpdesk_version, system_formation_actor
):
    assert system_formation_actor.is_staff
    seat = formation.ready_checks.get(role__code="BACKEND_DEVELOPER", is_current=True)
    decline_ready_check(ready_check_id=seat.id, user=seat.user)
    before = list(
        EmailNotice.objects.order_by("business_event_key").values_list(
            "event_type",
            "business_event_key",
        )
    )

    process_project_readiness_arrival(project_version_id=helpdesk_version.id)

    after = list(
        EmailNotice.objects.order_by("business_event_key").values_list(
            "event_type",
            "business_event_key",
        )
    )
    assert after == before
    assert after
    assert {event_type for event_type, _key in after} == {NoticeEventType.READY_CHECK_SEATED}
    seat.refresh_from_db()
    assert seat.is_current is True
    assert seat.status == ReadyCheckStatus.DECLINED


def test_sendable_seated_notice_is_sent_with_its_stored_payload(monkeypatch, formation):
    calls = _configure(monkeypatch)
    notice = EmailNotice.objects.get(
        ready_check__formation=formation,
        ready_check__role__code="PRODUCT_DESIGNER",
    )
    stored_payload = notice.payload
    stored_key = notice.provider_idempotency_key

    outcome = deliver_one_notice(
        notice_id=notice.id,
        now=timezone.now(),
        config=notice_delivery_config(),
    )

    notice.refresh_from_db()
    assert outcome == "accepted"
    assert calls == [
        {
            "idempotency_key": stored_key,
            "payload": stored_payload,
            "from_address": "notices@example.com",
            "site_url": "https://example.test",
        }
    ]
    assert notice.status == NoticeDeliveryStatus.ACCEPTED
    assert notice.payload == stored_payload
    assert notice.provider_idempotency_key == stored_key
    assert notice.fencing_token is not None
    assert "https://example.test" not in json.dumps(notice.payload)


def test_business_event_key_is_unique(formation):
    notice = EmailNotice.objects.filter(ready_check__formation=formation).first()
    assert notice is not None
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            EmailNotice.objects.create(
                event_type=notice.event_type,
                business_event_key=notice.business_event_key,
                provider_idempotency_key=str(uuid4()),
                payload=notice.payload,
                ready_check=notice.ready_check,
                user=notice.user,
            )
