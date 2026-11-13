"""Email-notice decisions that can be checked without a database connection."""

import importlib
import inspect
import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from io import StringIO
from types import SimpleNamespace
from uuid import uuid4

import pytest

from apps.formations.arrival import _fill_one_vacant_seat
from apps.formations.management.commands.recover_email_notice import (
    Command as RecoverCommand,
)
from apps.formations.management.commands.send_email_notices import Command
from apps.formations.models import NoticeDeliveryStatus, NoticeEventType, ReadyCheckStatus
from apps.formations.notice_delivery import (
    AMBIGUOUS_RETRY_WINDOW,
    LEASE_DURATION,
    READY_CHECK_NOTICE_PATH,
    LookupResult,
    NoticeDeliveryConfig,
    NoticeDeliveryNotConfigured,
    ProviderResultKind,
    apply_claim,
    apply_result,
    build_resend_request,
    canonical_payload_text,
    classify_http_response,
    decide_claim,
    decide_outcome_unknown_recovery,
    decide_result,
    deliver_due_notices,
    lookup_resend_acceptance_by_idempotency_key,
    notice_delivery_config,
    post_resend_email,
    project_started_notice_payload,
    record_project_started_notices,
    record_ready_check_seated_notices,
    recover_outcome_unknown_notice,
    rotate_provider_idempotency_key,
    seated_notice_payload,
    store_provider_result,
)
from apps.formations.services import (
    _ensure_team_and_project_run_locked,
    _respond_to_ready_check,
    create_team_formation,
    replace_ready_check_member,
)


NOW = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)
CONFIG_NAMES = ("RESEND_API_KEY", "NOTICE_FROM_ADDRESS", "NOTICE_SITE_URL")


def _payload(**overrides):
    payload = seated_notice_payload(
        ready_check_id=uuid4(),
        user_id=uuid4(),
        registration_email="member@example.com",
        role_code="BACKEND_DEVELOPER",
        project_name="Helpdesk Lite",
        started_at=NOW - timedelta(hours=1),
        expires_at=NOW + timedelta(hours=47),
    )
    payload.update(overrides)
    return payload


def _state(**overrides):
    from apps.formations.notice_delivery import NoticeState

    payload = overrides.pop("payload", None) or _payload()
    values = {
        "status": NoticeDeliveryStatus.PENDING,
        "event_type": NoticeEventType.READY_CHECK_SEATED,
        "payload": payload,
        "provider_idempotency_key": "provider-key-1",
        "retained_provider_idempotency_keys": (),
        "fencing_token": None,
        "first_claimed_at": None,
        "lease_expires_at": None,
        "ready_check_is_current": True,
        "ready_check_status": ReadyCheckStatus.PENDING,
        "ready_check_expires_at": NOW + timedelta(hours=47),
    }
    values.update(overrides)
    return NoticeState(**values)


def _clear_notice_env(monkeypatch):
    for name in CONFIG_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_notice_events_are_only_seated_and_project_start():
    assert set(NoticeEventType.values) == {"ready_check_seated", "project_started"}


def test_seated_payload_is_structured_and_has_no_prose_from_or_absolute_url():
    ready_check_id = uuid4()
    user_id = uuid4()
    started_at = NOW - timedelta(minutes=5)
    expires_at = started_at + timedelta(hours=48)
    payload = seated_notice_payload(
        ready_check_id=ready_check_id,
        user_id=user_id,
        registration_email="member@example.com",
        role_code="FRONTEND_DEVELOPER",
        project_name="Helpdesk Lite",
        started_at=started_at,
        expires_at=expires_at,
    )

    assert payload == {
        "event_type": "ready_check_seated",
        "ready_check_id": str(ready_check_id),
        "user_id": str(user_id),
        "registration_email": "member@example.com",
        "role_code": "FRONTEND_DEVELOPER",
        "project_name": "Helpdesk Lite",
        "started_at": started_at.isoformat(),
        "expires_at": expires_at.isoformat(),
        "path": "/ready-check",
    }
    assert payload["path"] == READY_CHECK_NOTICE_PATH
    encoded = json.dumps(payload)
    assert "http://" not in encoded
    assert "https://" not in encoded
    assert "from" not in payload


def test_project_start_payload_names_only_that_member():
    project_run_id = uuid4()
    user_id = uuid4()
    payload = project_started_notice_payload(
        project_run_id=project_run_id,
        user_id=user_id,
        registration_email="member@example.com",
        role_code="PRODUCT_DESIGNER",
        project_name="Helpdesk Lite",
        started_at=NOW,
    )

    assert set(payload) == {
        "event_type",
        "project_run_id",
        "user_id",
        "registration_email",
        "role_code",
        "project_name",
        "started_at",
    }
    assert payload["event_type"] == "project_started"
    assert "path" not in payload
    assert "expires_at" not in payload
    assert "http://" not in json.dumps(payload)
    assert "https://" not in json.dumps(payload)


def test_delivery_module_does_not_compose_notice_sentences_or_open_dotenv():
    source = inspect.getsource(
        importlib.import_module("apps.formations.notice_delivery")
    ).lower()
    assert "load_dotenv" not in source
    assert "dotenv" not in source
    for phrase in ("you have", "you are", "has started", "please confirm", "noreply@"):
        assert phrase not in source


def test_seating_and_project_start_record_notices_inside_the_existing_transaction():
    formation_source = inspect.getsource(create_team_formation)
    replacement_source = inspect.getsource(replace_ready_check_member)
    completion_source = inspect.getsource(_ensure_team_and_project_run_locked)
    response_source = inspect.getsource(_respond_to_ready_check)

    assert "@transaction.atomic" in formation_source
    assert "record_ready_check_seated_notices(" in formation_source
    assert "on_commit" not in formation_source
    assert "@transaction.atomic" in replacement_source
    assert "record_ready_check_seated_notices(" in replacement_source
    assert "on_commit" not in replacement_source
    assert "if project_run_created:" in completion_source
    assert "record_project_started_notices(" in completion_source
    assert "on_commit" not in completion_source
    assert "with transaction.atomic():" in response_source
    assert "_ensure_team_and_project_run_locked(" in response_source


def test_empty_inputs_do_not_create_a_waiting_notice(monkeypatch):
    monkeypatch.setattr("apps.formations.notice_delivery.User.objects", None)
    monkeypatch.setattr("apps.formations.notice_delivery.EmailNotice.objects", None)

    record_ready_check_seated_notices(
        ready_checks=[],
        role_code_by_user_id={},
        project_version_id=uuid4(),
    )
    record_project_started_notices(project_run=object(), ready_checks=[])


def test_empty_seat_does_not_call_replacement_or_define_a_waiting_event(monkeypatch):
    monkeypatch.setattr(
        "apps.formations.arrival._oldest_candidate",
        lambda **kwargs: None,
    )

    def forbid_replace(**kwargs):
        raise AssertionError("empty seat must not seat or notify anyone")

    monkeypatch.setattr(
        "apps.formations.arrival.replace_ready_check_member",
        forbid_replace,
    )
    seat = SimpleNamespace(
        id=uuid4(),
        formation_id=uuid4(),
        role_id=uuid4(),
        user_id=uuid4(),
        formation=SimpleNamespace(project_version_id=uuid4()),
    )

    _fill_one_vacant_seat(seat=seat, actor=object())

    assert "waiting" not in set(NoticeEventType.values)


def test_outbox_migration_follows_the_system_actor_migration():
    migration = importlib.import_module(
        "apps.formations.migrations.0016_email_notice_outbox"
    )
    assert (
        "formations",
        "0015_system_formation_actor",
    ) in migration.Migration.dependencies
    create = migration.Migration.operations[0]
    assert create.name == "EmailNotice"
    fields = dict(create.fields)
    assert fields["business_event_key"].unique is True
    assert fields["provider_idempotency_key"].unique is True
    assert "payload" in fields
    assert "fencing_token" in fields
    assert "first_claimed_at" in fields
    assert "lease_expires_at" in fields
    assert "retained_provider_idempotency_keys" in fields
    constraint_names = {constraint.name for constraint in create.options["constraints"]}
    assert "formations_notice_event_known" in constraint_names
    assert "formations_notice_target_match" in constraint_names


def test_send_command_documents_the_five_minute_os_scheduler():
    help_text = Command.help
    docstring = Command.__doc__ or ""
    assert "every 5 minutes" in help_text
    assert "not Celery" in help_text
    assert "gunicorn" in help_text
    assert "every 5 minutes" in docstring
    assert "Celery" in docstring
    assert "gunicorn" in docstring
    assert "process environment" in (inspect.getmodule(Command).__doc__ or "")


def test_recovery_command_documents_lookup_then_explicit_resend():
    help_text = RecoverCommand.help
    assert "existing" in help_text
    assert "new provider key" in help_text
    assert "old key" in help_text
    assert "can duplicate" in help_text
    assert "does not create a second business event" in help_text
    assert "bulk_create" not in inspect.getsource(recover_outcome_unknown_notice)
    assert ".create(" not in inspect.getsource(recover_outcome_unknown_notice)


@pytest.mark.parametrize("missing", CONFIG_NAMES)
@pytest.mark.parametrize("blank", [False, True])
def test_missing_notice_configuration_is_not_a_send(monkeypatch, missing, blank):
    _clear_notice_env(monkeypatch)
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("NOTICE_FROM_ADDRESS", "notices@example.com")
    monkeypatch.setenv("NOTICE_SITE_URL", "https://example.test")
    if blank:
        monkeypatch.setenv(missing, "   ")
    else:
        monkeypatch.delenv(missing)

    assert notice_delivery_config() is None

    def forbid_query(now):
        raise AssertionError("unconfigured delivery must not query notices")

    def forbid_post(**kwargs):
        raise AssertionError("unconfigured delivery must not call Resend")

    monkeypatch.setattr("apps.formations.notice_delivery.due_notice_ids", forbid_query)
    monkeypatch.setattr("apps.formations.notice_delivery.post_resend_email", forbid_post)
    monkeypatch.setattr(
        "apps.formations.management.commands.send_email_notices.deliver_due_notices",
        forbid_post,
    )
    counts = deliver_due_notices(now=NOW, config=None)
    command = Command()
    command.stdout = StringIO()
    command.handle()

    assert counts["failed"] == 0
    assert counts["outcome_unknown"] == 0
    assert counts["accepted"] == 0
    output = command.stdout.getvalue()
    assert "No provider call was made" in output
    assert "left pending" in output


def test_configured_request_sends_the_frozen_payload_with_the_same_key(monkeypatch):
    payload = _payload()
    config = NoticeDeliveryConfig(
        api_key="test-key",
        from_address="notices@example.com",
        site_url="https://example.test",
    )
    captured = {}

    class Response:
        status = 200

        def read(self):
            return b'{"id":"email_1"}'

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    def fake_urlopen(request, timeout=0):
        captured["timeout"] = timeout
        captured["body"] = request.data
        captured["headers"] = {name.lower(): value for name, value in request.header_items()}
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    first = build_resend_request(
        from_address=config.from_address,
        site_url=config.site_url,
        payload=payload,
    )
    second = build_resend_request(
        from_address=config.from_address,
        site_url=config.site_url,
        payload=payload,
    )
    result = post_resend_email(
        config=config,
        idempotency_key="provider-key-1",
        payload=payload,
    )

    assert first == second
    assert json.loads(first["text"]) == payload
    assert first["text"] == canonical_payload_text(payload)
    assert "https://example.test" not in first["text"]
    assert first["from"] == "notices@example.com"
    assert first["to"] == ["member@example.com"]
    assert first["subject"] == payload["event_type"]
    assert first["headers"]["X-Prolearn-Notice-Link"] == "https://example.test/ready-check"
    assert result.kind == ProviderResultKind.ACCEPTED
    body = json.loads(captured["body"].decode("utf-8"))
    assert json.loads(body["text"]) == payload
    assert captured["headers"]["idempotency-key"] == "provider-key-1"
    assert captured["headers"]["authorization"] == "Bearer test-key"
    assert captured["timeout"] == 10


def test_timeout_and_connection_drop_are_ambiguous(monkeypatch):
    payload = _payload()
    config = NoticeDeliveryConfig("test-key", "notices@example.com", "https://example.test")

    def timeout(request, timeout=0):
        raise TimeoutError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", timeout)
    assert (
        post_resend_email(
            config=config,
            idempotency_key="provider-key-1",
            payload=payload,
        ).kind
        == ProviderResultKind.AMBIGUOUS
    )

    def dropped(request, timeout=0):
        raise urllib.error.URLError("connection dropped")

    monkeypatch.setattr(urllib.request, "urlopen", dropped)
    assert (
        post_resend_email(
            config=config,
            idempotency_key="provider-key-1",
            payload=payload,
        ).kind
        == ProviderResultKind.AMBIGUOUS
    )


def _http_error(code, body):
    return urllib.error.HTTPError(
        "https://api.resend.com/emails",
        code,
        "error",
        EmailMessage(),
        io.BytesIO(body),
    )


@pytest.mark.parametrize(
    ("code", "body", "kind"),
    [
        (200, b'{"id":"email_1"}', ProviderResultKind.ACCEPTED),
        (422, b'{"name":"validation_error"}', ProviderResultKind.REJECTED),
        (401, b'{"name":"missing_api_key"}', ProviderResultKind.REJECTED),
        (503, b"", ProviderResultKind.AMBIGUOUS),
        (429, b"", ProviderResultKind.AMBIGUOUS),
        (409, b'{"name":"concurrent_idempotent_requests"}', ProviderResultKind.AMBIGUOUS),
        (409, b"", ProviderResultKind.AMBIGUOUS),
        (409, b'{"name":"invalid_idempotent_request"}', ProviderResultKind.REJECTED),
    ],
)
def test_provider_response_classification(code, body, kind):
    assert classify_http_response(status_code=code, raw_body=body).kind == kind


def test_lookup_does_not_invent_a_resend_endpoint(monkeypatch):
    def forbid_urlopen(*args, **kwargs):
        raise AssertionError("lookup must not call Resend")

    monkeypatch.setattr(urllib.request, "urlopen", forbid_urlopen)
    source = inspect.getsource(lookup_resend_acceptance_by_idempotency_key)
    assert "urlopen" not in source
    assert (
        lookup_resend_acceptance_by_idempotency_key(
            api_key="test-key",
            idempotency_key="provider-key-1",
        )
        == LookupResult.UNAVAILABLE
    )
    with pytest.raises(NoticeDeliveryNotConfigured):
        lookup_resend_acceptance_by_idempotency_key(
            api_key="   ",
            idempotency_key="provider-key-1",
        )


def test_sendable_seated_notice_is_claimed_once():
    state = _state()
    token = uuid4()
    decision = decide_claim(state, now=NOW, new_fencing_token=token)
    claimed = apply_claim(state, decision)

    assert decision.action == "claim"
    assert decision.fencing_token == token
    assert decision.lease_expires_at == NOW + timedelta(minutes=2)
    assert decision.first_claimed_at == NOW
    assert claimed.provider_idempotency_key == state.provider_idempotency_key
    assert claimed.payload is state.payload
    assert (
        decide_claim(
            claimed,
            now=NOW + timedelta(seconds=30),
            new_fencing_token=uuid4(),
        ).action
        == "skip"
    )


def test_expired_lease_can_be_reclaimed_with_a_new_fencing_token():
    payload = _payload()
    state = _state(
        status=NoticeDeliveryStatus.SENDING,
        payload=payload,
        provider_idempotency_key="provider-key-1",
        fencing_token=uuid4(),
        first_claimed_at=NOW - timedelta(minutes=10),
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    new_token = uuid4()
    decision = decide_claim(state, now=NOW, new_fencing_token=new_token)
    claimed = apply_claim(state, decision)

    assert decision.action == "claim"
    assert claimed.fencing_token == new_token
    assert claimed.fencing_token != state.fencing_token
    assert claimed.provider_idempotency_key == "provider-key-1"
    assert claimed.payload is payload
    assert claimed.first_claimed_at == state.first_claimed_at


@pytest.mark.parametrize(
    ("status", "is_current", "expires_at"),
    [
        (ReadyCheckStatus.DECLINED, True, NOW + timedelta(hours=1)),
        (ReadyCheckStatus.EXPIRED, True, NOW + timedelta(hours=1)),
        (ReadyCheckStatus.CONFIRMED, True, NOW + timedelta(hours=1)),
        (ReadyCheckStatus.PENDING, False, NOW + timedelta(hours=1)),
        (ReadyCheckStatus.PENDING, True, NOW),
        (ReadyCheckStatus.PENDING, True, NOW - timedelta(seconds=1)),
    ],
)
def test_unsendable_seated_notice_is_cancelled_and_not_claimed(status, is_current, expires_at):
    original_expires = expires_at
    payload = _payload()
    state = _state(
        payload=payload,
        ready_check_status=status,
        ready_check_is_current=is_current,
        ready_check_expires_at=expires_at,
        provider_idempotency_key="provider-key-1",
    )
    decision = decide_claim(state, now=NOW, new_fencing_token=uuid4())
    applied = apply_claim(state, decision)

    assert decision.action == "cancel"
    assert applied.status == NoticeDeliveryStatus.CANCELLED
    assert applied.provider_idempotency_key == "provider-key-1"
    assert applied.payload is payload
    assert applied.ready_check_expires_at == original_expires
    assert decide_claim(applied, now=NOW, new_fencing_token=uuid4()).action == "skip"


def test_project_start_is_not_cancelled_because_a_ready_check_expired():
    state = _state(
        event_type=NoticeEventType.PROJECT_STARTED,
        ready_check_status=ReadyCheckStatus.EXPIRED,
        ready_check_is_current=False,
        ready_check_expires_at=NOW - timedelta(hours=2),
    )
    token = uuid4()
    decision = decide_claim(state, now=NOW, new_fencing_token=token)

    assert decision.action == "claim"
    assert decision.fencing_token == token
    assert decision.lease_expires_at == NOW + LEASE_DURATION
    assert LEASE_DURATION == timedelta(minutes=2)


def test_claim_fencing_rejects_a_stale_token():
    current_token = uuid4()
    stale_token = uuid4()
    payload = _payload()
    state = _state(
        status=NoticeDeliveryStatus.SENDING,
        fencing_token=current_token,
        first_claimed_at=NOW - timedelta(minutes=1),
        lease_expires_at=NOW + timedelta(minutes=1),
        payload=payload,
        provider_idempotency_key="provider-key-1",
    )
    decision = decide_result(
        state,
        claim_fencing_token=stale_token,
        result_kind=ProviderResultKind.ACCEPTED,
        now=NOW,
    )
    applied = apply_result(state, decision)

    assert decision.action == "reject_stale"
    assert applied == state
    assert applied.fencing_token == current_token
    assert applied.provider_idempotency_key == "provider-key-1"
    assert applied.payload is payload


def test_store_result_rejects_a_stale_fencing_token_without_writing(monkeypatch):
    token = uuid4()
    row = SimpleNamespace(
        id=uuid4(),
        status=NoticeDeliveryStatus.SENDING,
        event_type=NoticeEventType.PROJECT_STARTED,
        payload=_payload(),
        provider_idempotency_key="provider-key-1",
        retained_provider_idempotency_keys=[],
        fencing_token=token,
        first_claimed_at=NOW - timedelta(minutes=1),
        lease_expires_at=NOW + timedelta(minutes=1),
    )
    calls = []

    class Query:
        def __init__(self, kwargs):
            self.kwargs = kwargs

        def _matches(self):
            return all(getattr(row, key) == value for key, value in self.kwargs.items())

        def first(self):
            calls.append(("first", self.kwargs))
            return row if self._matches() else None

        def update(self, **kwargs):
            calls.append(("update", kwargs))
            return 0

    class Manager:
        def filter(self, **kwargs):
            calls.append(("filter", kwargs))
            return Query(kwargs)

    monkeypatch.setattr("apps.formations.notice_delivery.EmailNotice.objects", Manager())
    stored = store_provider_result(
        notice_id=row.id,
        fencing_token=uuid4(),
        result_kind=ProviderResultKind.ACCEPTED,
        now=NOW,
    )

    assert stored is False
    assert row.status == NoticeDeliveryStatus.SENDING
    assert row.provider_idempotency_key == "provider-key-1"
    assert not any(name == "update" for name, *_ in calls)
    assert any(
        name == "filter" and kwargs.get("fencing_token") != token
        for name, kwargs in calls
        if name == "filter"
    )


def test_ambiguous_retry_keeps_the_same_provider_key_and_payload():
    payload = _payload()
    key = "provider-key-1"
    first_token = uuid4()
    state = _state(
        status=NoticeDeliveryStatus.SENDING,
        payload=payload,
        provider_idempotency_key=key,
        fencing_token=first_token,
        first_claimed_at=NOW - timedelta(minutes=30),
        lease_expires_at=NOW - timedelta(minutes=3),
    )
    ambiguous = decide_result(
        state,
        claim_fencing_token=first_token,
        result_kind=ProviderResultKind.AMBIGUOUS,
        now=NOW,
    )
    retained = apply_result(state, ambiguous)
    second_token = uuid4()
    reclaim = decide_claim(retained, now=NOW, new_fencing_token=second_token)
    reclaimed = apply_claim(retained, reclaim)

    assert ambiguous.action == "retain"
    assert ambiguous.provider_idempotency_key == key
    assert ambiguous.payload == payload
    assert retained.provider_idempotency_key == key
    assert retained.payload is payload
    assert reclaim.action == "claim"
    assert reclaim.fencing_token == second_token
    assert reclaim.fencing_token != first_token
    assert reclaimed.provider_idempotency_key == key
    assert reclaimed.payload is payload
    assert reclaimed.first_claimed_at == state.first_claimed_at
    assert "provider_idempotency_key" not in reclaim.__dataclass_fields__


def test_ambiguous_result_after_24_hours_becomes_outcome_unknown_without_a_new_key():
    payload = _payload()
    token = uuid4()
    first_claimed_at = NOW - AMBIGUOUS_RETRY_WINDOW
    state = _state(
        event_type=NoticeEventType.PROJECT_STARTED,
        status=NoticeDeliveryStatus.SENDING,
        payload=payload,
        provider_idempotency_key="provider-key-1",
        fencing_token=token,
        first_claimed_at=first_claimed_at,
        lease_expires_at=NOW - timedelta(minutes=3),
        ready_check_status=ReadyCheckStatus.EXPIRED,
        ready_check_is_current=False,
        ready_check_expires_at=NOW - timedelta(days=1),
    )
    before_send = decide_claim(state, now=NOW, new_fencing_token=uuid4())
    unresolved = apply_claim(state, before_send)
    late_result = decide_result(
        state,
        claim_fencing_token=token,
        result_kind=ProviderResultKind.AMBIGUOUS,
        now=NOW,
    )
    recorded = apply_result(state, late_result)

    assert before_send.action == "outcome_unknown"
    assert unresolved.status == NoticeDeliveryStatus.OUTCOME_UNKNOWN
    assert unresolved.provider_idempotency_key == "provider-key-1"
    assert unresolved.payload is payload
    assert decide_claim(unresolved, now=NOW, new_fencing_token=uuid4()).action == "skip"
    assert late_result.action == "store"
    assert late_result.status == NoticeDeliveryStatus.OUTCOME_UNKNOWN
    assert recorded.provider_idempotency_key == "provider-key-1"
    assert recorded.payload is payload
    assert decide_claim(recorded, now=NOW, new_fencing_token=uuid4()).action == "skip"


def test_inside_the_24_hour_window_an_expired_lease_is_still_retried():
    state = _state(
        event_type=NoticeEventType.PROJECT_STARTED,
        status=NoticeDeliveryStatus.SENDING,
        fencing_token=uuid4(),
        first_claimed_at=NOW - AMBIGUOUS_RETRY_WINDOW + timedelta(microseconds=1),
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    decision = decide_claim(state, now=NOW, new_fencing_token=uuid4())

    assert decision.action == "claim"
    assert decision.first_claimed_at == state.first_claimed_at


def test_definite_rejection_becomes_failed_and_is_not_retried():
    payload = _payload()
    token = uuid4()
    state = _state(
        status=NoticeDeliveryStatus.SENDING,
        payload=payload,
        provider_idempotency_key="provider-key-1",
        fencing_token=token,
        first_claimed_at=NOW - timedelta(minutes=5),
        lease_expires_at=NOW + timedelta(minutes=1),
    )
    decision = decide_result(
        state,
        claim_fencing_token=token,
        result_kind=ProviderResultKind.REJECTED,
        now=NOW,
    )
    failed = apply_result(state, decision)

    assert decision.action == "store"
    assert decision.status == NoticeDeliveryStatus.FAILED
    assert failed.status == NoticeDeliveryStatus.FAILED
    assert failed.provider_idempotency_key == "provider-key-1"
    assert failed.payload is payload
    assert failed.fencing_token == token
    assert decide_claim(
        failed,
        now=NOW + timedelta(minutes=10),
        new_fencing_token=uuid4(),
    ).action == "skip"


def test_matching_rejection_update_does_not_rotate_the_provider_key(monkeypatch):
    token = uuid4()
    row = SimpleNamespace(
        id=uuid4(),
        status=NoticeDeliveryStatus.SENDING,
        event_type=NoticeEventType.PROJECT_STARTED,
        payload={"event_type": "project_started", "user_id": "1"},
        provider_idempotency_key="provider-key-1",
        retained_provider_idempotency_keys=[],
        fencing_token=token,
        first_claimed_at=NOW - timedelta(minutes=5),
        lease_expires_at=NOW + timedelta(minutes=1),
    )
    updates = []

    class Query:
        def __init__(self, kwargs):
            self.kwargs = kwargs

        def _matches(self):
            return all(getattr(row, key) == value for key, value in self.kwargs.items())

        def first(self):
            return row if self._matches() else None

        def update(self, **kwargs):
            updates.append(kwargs)
            if not self._matches():
                return 0
            for key, value in kwargs.items():
                setattr(row, key, value)
            return 1

    class Manager:
        def filter(self, **kwargs):
            return Query(kwargs)

    monkeypatch.setattr("apps.formations.notice_delivery.EmailNotice.objects", Manager())
    stored = store_provider_result(
        notice_id=row.id,
        fencing_token=token,
        result_kind=ProviderResultKind.REJECTED,
        now=NOW,
    )

    assert stored is True
    assert updates == [{"status": NoticeDeliveryStatus.FAILED, "lease_expires_at": None}]
    assert row.provider_idempotency_key == "provider-key-1"
    assert "payload" not in updates[0]


@pytest.mark.parametrize(
    ("lookup", "explicit_resend", "action"),
    [
        (LookupResult.FOUND, False, "record_accepted"),
        (LookupResult.FOUND, True, "record_accepted"),
        (LookupResult.NOT_FOUND, False, "leave_unknown"),
        (LookupResult.NOT_FOUND, True, "resend_with_new_key"),
        (LookupResult.UNAVAILABLE, False, "leave_unknown"),
        (LookupResult.UNAVAILABLE, True, "resend_with_new_key"),
    ],
)
def test_outcome_unknown_recovery_decision_table(lookup, explicit_resend, action):
    decision = decide_outcome_unknown_recovery(
        status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
        lookup=lookup,
        explicit_resend=explicit_resend,
    )
    assert decision.action == action


def test_recovery_refuses_rows_that_are_not_outcome_unknown():
    decision = decide_outcome_unknown_recovery(
        status=NoticeDeliveryStatus.FAILED,
        lookup=LookupResult.NOT_FOUND,
        explicit_resend=True,
    )
    assert decision.action == "refuse"


def test_explicit_recovery_keeps_the_old_provider_key():
    current, retained = rotate_provider_idempotency_key(
        current_key="old-key",
        retained_keys=["older-key"],
        new_key="new-key",
    )

    assert current == "new-key"
    assert retained == ["older-key", "old-key"]
    with pytest.raises(ValueError):
        rotate_provider_idempotency_key(
            current_key="old-key",
            retained_keys=["older-key"],
            new_key="old-key",
        )
