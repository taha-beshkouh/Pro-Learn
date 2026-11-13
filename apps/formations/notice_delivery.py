"""Transactional outbox for Ready Check seated and project-start notices.

The provider is Resend. Notice sentences, the From address, and the absolute
site URL are not composed or stored here. From and the site URL are read from
the process environment at send time. A missing setting does not call Resend
and does not mark a row failed or outcome_unknown.

Resend acceptance is not delivery to an inbox. This module does not handle
bounces and does not verify the registration email.

Automatic retry keeps the provider idempotency key and the stored payload.
The fencing token changes on every claim. Those three identifiers stay separate.
"""

import copy
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.formations.models import (
    EmailNotice,
    NoticeDeliveryStatus,
    NoticeEventType,
    ReadyCheck,
    ReadyCheckStatus,
)
from apps.profiles.models import Role
from apps.projects.models import ProjectTemplate


READY_CHECK_NOTICE_PATH = "/ready-check"
LEASE_DURATION = timedelta(minutes=2)
AMBIGUOUS_RETRY_WINDOW = timedelta(hours=24)
RESEND_EMAILS_URL = "https://api.resend.com/emails"
RESEND_TIMEOUT_SECONDS = 10

RESEND_API_KEY_ENV = "RESEND_API_KEY"
NOTICE_FROM_ADDRESS_ENV = "NOTICE_FROM_ADDRESS"
NOTICE_SITE_URL_ENV = "NOTICE_SITE_URL"


class ProviderResultKind:
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    AMBIGUOUS = "ambiguous"


class LookupResult:
    FOUND = "found"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"


class NoticeDeliveryNotConfigured(Exception):
    """A provider call was refused because the process environment is incomplete."""


@dataclass(frozen=True)
class NoticeDeliveryConfig:
    api_key: str
    from_address: str
    site_url: str


@dataclass(frozen=True)
class ProviderResult:
    kind: str


@dataclass(frozen=True)
class NoticeState:
    status: str
    event_type: str
    payload: dict
    provider_idempotency_key: str
    retained_provider_idempotency_keys: tuple[str, ...]
    fencing_token: UUID | None
    first_claimed_at: datetime | None
    lease_expires_at: datetime | None
    ready_check_is_current: bool | None = None
    ready_check_status: str | None = None
    ready_check_expires_at: datetime | None = None


@dataclass(frozen=True)
class ClaimDecision:
    action: str
    status: str | None = None
    fencing_token: UUID | None = None
    lease_expires_at: datetime | None = None
    first_claimed_at: datetime | None = None


@dataclass(frozen=True)
class ResultDecision:
    action: str
    status: str | None = None
    provider_idempotency_key: str | None = None
    payload: dict | None = None


@dataclass(frozen=True)
class RecoveryDecision:
    action: str


def _process_env(name: str) -> str | None:
    """Read one setting from the process environment and nowhere else."""

    value = os.environ.get(name)
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return stripped


def notice_delivery_config() -> NoticeDeliveryConfig | None:
    """Return send settings, or None when any required value is unset.

    Values come from the process environment. This function does not open an
    environment file and does not read Django settings.
    """

    api_key = _process_env(RESEND_API_KEY_ENV)
    from_address = _process_env(NOTICE_FROM_ADDRESS_ENV)
    site_url = _process_env(NOTICE_SITE_URL_ENV)
    if api_key is None or from_address is None or site_url is None:
        return None
    return NoticeDeliveryConfig(
        api_key=api_key,
        from_address=from_address,
        site_url=site_url,
    )


def seated_business_event_key(ready_check_id) -> str:
    return f"ready_check_seated:{ready_check_id}"


def project_started_business_event_key(project_run_id, user_id) -> str:
    return f"project_started:{project_run_id}:{user_id}"


def new_provider_idempotency_key() -> str:
    return str(uuid4())


def seated_notice_payload(
    *,
    ready_check_id,
    user_id,
    registration_email: str,
    role_code: str,
    project_name: str,
    started_at,
    expires_at,
) -> dict:
    """Frozen seated-notice facts. No sentences, From address, or absolute URL."""

    return {
        "event_type": NoticeEventType.READY_CHECK_SEATED,
        "ready_check_id": str(ready_check_id),
        "user_id": str(user_id),
        "registration_email": registration_email,
        "role_code": role_code,
        "project_name": project_name,
        "started_at": started_at.isoformat(),
        "expires_at": expires_at.isoformat(),
        "path": READY_CHECK_NOTICE_PATH,
    }


def project_started_notice_payload(
    *,
    project_run_id,
    user_id,
    registration_email: str,
    role_code: str,
    project_name: str,
    started_at,
) -> dict:
    """Frozen project-start facts for one current member. No other names."""

    return {
        "event_type": NoticeEventType.PROJECT_STARTED,
        "project_run_id": str(project_run_id),
        "user_id": str(user_id),
        "registration_email": registration_email,
        "role_code": role_code,
        "project_name": project_name,
        "started_at": started_at.isoformat(),
    }


def canonical_payload_text(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def notice_link(*, site_url: str, path: str) -> str:
    return site_url.rstrip("/") + "/" + path.lstrip("/")


def build_resend_request(*, from_address: str, site_url: str, payload: dict) -> dict:
    """Build a Resend body around the unchanged stored payload.

    Resend requires from, to, and subject. The subject is the stored event
    type code. The text is the canonical JSON of the stored payload. No
    notice sentence is added. The absolute link is attached only as a header
    derived from the configured site URL and is not written back to the row.
    """

    headers = {"X-Prolearn-Site-Url": site_url}
    path = payload.get("path")
    if path:
        headers["X-Prolearn-Notice-Link"] = notice_link(site_url=site_url, path=path)
    return {
        "from": from_address,
        "to": [payload["registration_email"]],
        "subject": payload["event_type"],
        "text": canonical_payload_text(payload),
        "headers": headers,
    }


def _error_name(raw_body: bytes) -> str | None:
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("name"), str):
        return data["name"]
    return None


def classify_http_response(*, status_code: int, raw_body: bytes) -> ProviderResult:
    if 200 <= status_code < 300:
        return ProviderResult(kind=ProviderResultKind.ACCEPTED)
    if status_code in {408, 425, 429} or status_code >= 500:
        return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)
    if status_code == 409:
        name = _error_name(raw_body)
        if name in {None, "concurrent_idempotent_requests"}:
            return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)
        return ProviderResult(kind=ProviderResultKind.REJECTED)
    if 400 <= status_code < 500:
        return ProviderResult(kind=ProviderResultKind.REJECTED)
    return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)


def post_resend_email(
    *,
    config: NoticeDeliveryConfig,
    idempotency_key: str,
    payload: dict,
) -> ProviderResult:
    """POST the frozen payload to Resend. Timeouts and lost responses are ambiguous."""

    body = build_resend_request(
        from_address=config.from_address,
        site_url=config.site_url,
        payload=payload,
    )
    raw_body = json.dumps(
        body,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        RESEND_EMAILS_URL,
        data=raw_body,
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Idempotency-Key": idempotency_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=RESEND_TIMEOUT_SECONDS) as response:
            try:
                response.read()
            except OSError:
                return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)
            status_code = getattr(response, "status", None) or response.getcode()
    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read()
        except OSError:
            return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)
        return classify_http_response(status_code=exc.code, raw_body=error_body)
    except (urllib.error.URLError, TimeoutError, OSError):
        return ProviderResult(kind=ProviderResultKind.AMBIGUOUS)
    return classify_http_response(status_code=status_code, raw_body=b"")


def lookup_resend_acceptance_by_idempotency_key(
    *,
    api_key: str,
    idempotency_key: str,
) -> str:
    """Look up whether Resend already accepted this provider idempotency key.

    Call this when the API key is configured. Resend documents POST /emails
    with an Idempotency-Key header, and GET /emails/{email_id} by Resend's
    own email id. It does not document a lookup by the client idempotency
    key. This function does not call an invented endpoint. UNAVAILABLE means
    the lookup could not be performed, not that Resend rejected the key.
    """

    if api_key is None or not str(api_key).strip():
        raise NoticeDeliveryNotConfigured(
            "RESEND_API_KEY is unset. The lookup was not attempted."
        )
    if not idempotency_key:
        raise ValueError("idempotency_key is required")
    return LookupResult.UNAVAILABLE


def seated_notice_is_sendable(state: NoticeState, now: datetime) -> bool:
    if state.event_type != NoticeEventType.READY_CHECK_SEATED:
        return True
    if state.ready_check_is_current is not True:
        return False
    if state.ready_check_status != ReadyCheckStatus.PENDING:
        return False
    if state.ready_check_expires_at is None or now >= state.ready_check_expires_at:
        return False
    return True


def decide_claim(
    state: NoticeState,
    *,
    now: datetime,
    new_fencing_token: UUID,
) -> ClaimDecision:
    """Choose skip, cancel, outcome_unknown, or a new claim.

    A claim does not change the provider idempotency key or the payload.
    """

    if state.status in {
        NoticeDeliveryStatus.ACCEPTED,
        NoticeDeliveryStatus.FAILED,
        NoticeDeliveryStatus.CANCELLED,
        NoticeDeliveryStatus.OUTCOME_UNKNOWN,
    }:
        return ClaimDecision(action="skip")
    if state.status not in {
        NoticeDeliveryStatus.PENDING,
        NoticeDeliveryStatus.SENDING,
    }:
        return ClaimDecision(action="skip")
    if (
        state.status == NoticeDeliveryStatus.SENDING
        and state.lease_expires_at is not None
        and state.lease_expires_at > now
    ):
        return ClaimDecision(action="skip")
    if not seated_notice_is_sendable(state, now):
        return ClaimDecision(action="cancel", status=NoticeDeliveryStatus.CANCELLED)
    if (
        state.first_claimed_at is not None
        and now >= state.first_claimed_at + AMBIGUOUS_RETRY_WINDOW
    ):
        return ClaimDecision(
            action="outcome_unknown",
            status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
        )
    return ClaimDecision(
        action="claim",
        status=NoticeDeliveryStatus.SENDING,
        fencing_token=new_fencing_token,
        lease_expires_at=now + LEASE_DURATION,
        first_claimed_at=state.first_claimed_at or now,
    )


def decide_result(
    state: NoticeState,
    *,
    claim_fencing_token: UUID,
    result_kind: str,
    now: datetime,
) -> ResultDecision:
    """Store a provider result only for the fencing token that claimed the row."""

    if state.fencing_token != claim_fencing_token or state.status != NoticeDeliveryStatus.SENDING:
        return ResultDecision(action="reject_stale")
    if result_kind == ProviderResultKind.ACCEPTED:
        return ResultDecision(action="store", status=NoticeDeliveryStatus.ACCEPTED)
    if result_kind == ProviderResultKind.REJECTED:
        return ResultDecision(action="store", status=NoticeDeliveryStatus.FAILED)
    if result_kind != ProviderResultKind.AMBIGUOUS:
        return ResultDecision(action="reject_stale")
    if (
        state.first_claimed_at is not None
        and now >= state.first_claimed_at + AMBIGUOUS_RETRY_WINDOW
    ):
        return ResultDecision(
            action="store",
            status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
        )
    return ResultDecision(
        action="retain",
        status=NoticeDeliveryStatus.SENDING,
        provider_idempotency_key=state.provider_idempotency_key,
        payload=state.payload,
    )


def apply_claim(state: NoticeState, decision: ClaimDecision) -> NoticeState:
    if decision.action == "skip":
        return state
    if decision.action == "cancel":
        return replace(
            state,
            status=NoticeDeliveryStatus.CANCELLED,
            fencing_token=None,
            lease_expires_at=None,
        )
    if decision.action == "outcome_unknown":
        return replace(
            state,
            status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
            lease_expires_at=None,
        )
    if decision.action == "claim":
        return replace(
            state,
            status=NoticeDeliveryStatus.SENDING,
            fencing_token=decision.fencing_token,
            lease_expires_at=decision.lease_expires_at,
            first_claimed_at=decision.first_claimed_at,
        )
    raise ValueError(f"Unknown claim action: {decision.action}")


def apply_result(state: NoticeState, decision: ResultDecision) -> NoticeState:
    if decision.action in {"reject_stale", "retain"}:
        return state
    if decision.action == "store":
        return replace(state, status=decision.status, lease_expires_at=None)
    raise ValueError(f"Unknown result action: {decision.action}")


def decide_outcome_unknown_recovery(
    *,
    status: str,
    lookup: str,
    explicit_resend: bool,
) -> RecoveryDecision:
    """Decide how a human recovers one outcome_unknown row.

    FOUND records acceptance and does not send, even when a resend was asked
    for. A new send happens only as an explicit recovery, with a new provider
    key. NOT_FOUND and UNAVAILABLE do not send unless that explicit action is
    requested. The explicit send can duplicate when the lookup was wrong or
    could not be performed. It does not create a second business event.
    """

    if status != NoticeDeliveryStatus.OUTCOME_UNKNOWN:
        return RecoveryDecision(action="refuse")
    if lookup == LookupResult.FOUND:
        return RecoveryDecision(action="record_accepted")
    if explicit_resend and lookup in {LookupResult.NOT_FOUND, LookupResult.UNAVAILABLE}:
        return RecoveryDecision(action="resend_with_new_key")
    return RecoveryDecision(action="leave_unknown")


def rotate_provider_idempotency_key(
    *,
    current_key: str,
    retained_keys: list[str],
    new_key: str,
) -> tuple[str, list[str]]:
    """Return the new current key and the retained list, including the old key."""

    if not new_key or new_key == current_key or new_key in retained_keys:
        raise ValueError("The new provider idempotency key must stay distinct.")
    return new_key, [*retained_keys, current_key]


def state_from_notice(notice: EmailNotice, *, ready_check: ReadyCheck | None = None) -> NoticeState:
    is_current = None
    ready_status = None
    expires_at = None
    if notice.event_type == NoticeEventType.READY_CHECK_SEATED:
        if ready_check is None:
            is_current = False
        else:
            is_current = bool(ready_check.is_current)
            ready_status = ready_check.status
            expires_at = ready_check.expires_at
    retained = notice.retained_provider_idempotency_keys or []
    return NoticeState(
        status=notice.status,
        event_type=notice.event_type,
        payload=notice.payload,
        provider_idempotency_key=notice.provider_idempotency_key,
        retained_provider_idempotency_keys=tuple(retained),
        fencing_token=notice.fencing_token,
        first_claimed_at=notice.first_claimed_at,
        lease_expires_at=notice.lease_expires_at,
        ready_check_is_current=is_current,
        ready_check_status=ready_status,
        ready_check_expires_at=expires_at,
    )


def _project_name(project_version_id) -> str:
    return ProjectTemplate.objects.values_list("name", flat=True).get(
        versions__id=project_version_id
    )


def _registration_emails(user_ids) -> dict:
    unique_ids = list(dict.fromkeys(user_ids))
    emails = dict(User.objects.filter(id__in=unique_ids).values_list("id", "email"))
    if set(emails) != set(unique_ids) or any(not email for email in emails.values()):
        raise RuntimeError("A notice recipient has no registration email.")
    return emails


def record_ready_check_seated_notices(
    *,
    ready_checks,
    role_code_by_user_id: dict,
    project_version_id,
) -> None:
    """Insert one seated notice per Ready Check in the caller's transaction."""

    ready_checks = list(ready_checks)
    if not ready_checks:
        return
    emails = _registration_emails([ready_check.user_id for ready_check in ready_checks])
    project_name = _project_name(project_version_id)
    rows = []
    for ready_check in ready_checks:
        if ready_check.pk is None:
            raise RuntimeError("A seated notice requires a saved Ready Check.")
        payload = seated_notice_payload(
            ready_check_id=ready_check.id,
            user_id=ready_check.user_id,
            registration_email=emails[ready_check.user_id],
            role_code=role_code_by_user_id[ready_check.user_id],
            project_name=project_name,
            started_at=ready_check.started_at,
            expires_at=ready_check.expires_at,
        )
        rows.append(
            EmailNotice(
                event_type=NoticeEventType.READY_CHECK_SEATED,
                business_event_key=seated_business_event_key(ready_check.id),
                provider_idempotency_key=new_provider_idempotency_key(),
                retained_provider_idempotency_keys=[],
                status=NoticeDeliveryStatus.PENDING,
                payload=payload,
                ready_check=ready_check,
                user_id=ready_check.user_id,
            )
        )
    EmailNotice.objects.bulk_create(rows)


def record_project_started_notices(*, project_run, ready_checks) -> None:
    """Insert one project-start notice per current member in the caller's transaction."""

    ready_checks = list(ready_checks)
    if not ready_checks:
        return
    role_codes = dict(
        Role.objects.filter(
            id__in={ready_check.role_id for ready_check in ready_checks}
        ).values_list("id", "code")
    )
    emails = _registration_emails([ready_check.user_id for ready_check in ready_checks])
    project_name = _project_name(project_run.project_version_id)
    rows = []
    for ready_check in ready_checks:
        payload = project_started_notice_payload(
            project_run_id=project_run.id,
            user_id=ready_check.user_id,
            registration_email=emails[ready_check.user_id],
            role_code=role_codes[ready_check.role_id],
            project_name=project_name,
            started_at=project_run.started_at,
        )
        rows.append(
            EmailNotice(
                event_type=NoticeEventType.PROJECT_STARTED,
                business_event_key=project_started_business_event_key(
                    project_run.id,
                    ready_check.user_id,
                ),
                provider_idempotency_key=new_provider_idempotency_key(),
                retained_provider_idempotency_keys=[],
                status=NoticeDeliveryStatus.PENDING,
                payload=payload,
                project_run=project_run,
                user_id=ready_check.user_id,
            )
        )
    EmailNotice.objects.bulk_create(rows)


def _ready_check_for_notice(notice: EmailNotice) -> ReadyCheck | None:
    if notice.event_type != NoticeEventType.READY_CHECK_SEATED or notice.ready_check_id is None:
        return None
    return ReadyCheck.objects.select_for_update().filter(pk=notice.ready_check_id).first()


def ready_check_is_sendable_now(ready_check_id, now: datetime) -> bool:
    if ready_check_id is None:
        return False
    ready_check = (
        ReadyCheck.objects.filter(pk=ready_check_id)
        .only("is_current", "status", "expires_at")
        .first()
    )
    if ready_check is None:
        return False
    return (
        ready_check.is_current
        and ready_check.status == ReadyCheckStatus.PENDING
        and now < ready_check.expires_at
    )


def due_notice_ids(now: datetime):
    return (
        EmailNotice.objects.filter(
            Q(status=NoticeDeliveryStatus.PENDING)
            | Q(status=NoticeDeliveryStatus.SENDING, lease_expires_at__lte=now)
        )
        .order_by("created_at", "id")
        .values_list("id", flat=True)
    )


def _apply_terminal_decision(*, notice: EmailNotice, decision: ClaimDecision) -> int:
    updates = {
        "status": decision.status,
        "lease_expires_at": None,
    }
    if decision.action == "cancel":
        updates["fencing_token"] = None
    return EmailNotice.objects.filter(
        pk=notice.pk,
        status=notice.status,
        fencing_token=notice.fencing_token,
    ).update(**updates)


def store_provider_result(
    *,
    notice_id,
    fencing_token: UUID,
    result_kind: str,
    now: datetime,
) -> bool:
    """Persist a provider result only while the fencing token still matches."""

    notice = EmailNotice.objects.filter(
        id=notice_id,
        fencing_token=fencing_token,
        status=NoticeDeliveryStatus.SENDING,
    ).first()
    if notice is None:
        return False
    decision = decide_result(
        state_from_notice(notice),
        claim_fencing_token=fencing_token,
        result_kind=result_kind,
        now=now,
    )
    if decision.action == "reject_stale":
        return False
    if decision.action == "retain":
        return (
            EmailNotice.objects.filter(
                id=notice_id,
                fencing_token=fencing_token,
                status=NoticeDeliveryStatus.SENDING,
            ).exists()
        )
    updates = {"status": decision.status, "lease_expires_at": None}
    if decision.status == NoticeDeliveryStatus.ACCEPTED:
        updates["accepted_at"] = now
    updated = EmailNotice.objects.filter(
        id=notice_id,
        fencing_token=fencing_token,
        status=NoticeDeliveryStatus.SENDING,
    ).update(**updates)
    return updated == 1


def deliver_one_notice(*, notice_id, now: datetime, config: NoticeDeliveryConfig | None, post=None) -> str:
    """Claim one row, commit, then call the provider outside that transaction."""

    if config is None:
        return "not_configured"
    if post is None:
        post = post_resend_email
    with transaction.atomic():
        notice = EmailNotice.objects.select_for_update().get(pk=notice_id)
        ready_check = _ready_check_for_notice(notice)
        state = state_from_notice(notice, ready_check=ready_check)
        decision = decide_claim(state, now=now, new_fencing_token=uuid4())
        if decision.action == "skip":
            return "skipped"
        if decision.action == "claim" and (
            decision.fencing_token is None
            or decision.lease_expires_at is None
            or decision.first_claimed_at is None
        ):
            raise RuntimeError("A claim requires a new fencing token and a lease.")
        if decision.action in {"cancel", "outcome_unknown"}:
            updated = _apply_terminal_decision(notice=notice, decision=decision)
            # #region agent log
            try:
                import json, time
                with open(r"d:\TAHA\pro--learn\.cursor\debug-7c1acd.log", "a", encoding="utf-8") as _log:
                    _log.write(json.dumps({"sessionId": "7c1acd", "timestamp": int(time.time() * 1000), "location": "notice_delivery.py:deliver_one_notice", "message": "terminal notice decision", "hypothesisId": "D", "data": {"action": decision.action, "status": decision.status, "updated": updated}}) + "\n")
            except Exception:
                pass
            # #endregion
            return decision.status if updated == 1 else "skipped"
        updated = (
            EmailNotice.objects.filter(
                pk=notice.pk,
                status=notice.status,
                fencing_token=notice.fencing_token,
            )
            .filter(
                Q(status=NoticeDeliveryStatus.PENDING)
                | Q(
                    status=NoticeDeliveryStatus.SENDING,
                    lease_expires_at__lte=now,
                )
            )
            .update(
                status=NoticeDeliveryStatus.SENDING,
                fencing_token=decision.fencing_token,
                lease_expires_at=decision.lease_expires_at,
                first_claimed_at=decision.first_claimed_at,
            )
        )
        if updated != 1:
            return "skipped"
        claimed_payload = copy.deepcopy(notice.payload)
        claimed_key = notice.provider_idempotency_key
        claimed_token = decision.fencing_token
        event_type = notice.event_type
        ready_check_id = notice.ready_check_id

    if event_type == NoticeEventType.READY_CHECK_SEATED and not ready_check_is_sendable_now(
        ready_check_id,
        now,
    ):
        cancelled = EmailNotice.objects.filter(
            pk=notice_id,
            fencing_token=claimed_token,
            status=NoticeDeliveryStatus.SENDING,
        ).update(
            status=NoticeDeliveryStatus.CANCELLED,
            fencing_token=None,
            lease_expires_at=None,
        )
        return "cancelled" if cancelled == 1 else "stale"

    result = post(
        config=config,
        idempotency_key=claimed_key,
        payload=claimed_payload,
    )
    stored = store_provider_result(
        notice_id=notice_id,
        fencing_token=claimed_token,
        result_kind=result.kind,
        now=now,
    )
    if not stored:
        return "stale"
    if result.kind == ProviderResultKind.ACCEPTED:
        return "accepted"
    if result.kind == ProviderResultKind.REJECTED:
        return "failed"
    if now >= (state.first_claimed_at or now) + AMBIGUOUS_RETRY_WINDOW:
        return "outcome_unknown"
    return "ambiguous"


def deliver_due_notices(*, now: datetime, config: NoticeDeliveryConfig | None, post=None) -> dict[str, int]:
    counts = {
        "accepted": 0,
        "failed": 0,
        "cancelled": 0,
        "ambiguous": 0,
        "outcome_unknown": 0,
        "skipped": 0,
        "stale": 0,
        "not_configured": 0,
    }
    if config is None:
        return counts
    if post is None:
        post = post_resend_email
    for notice_id in list(due_notice_ids(now)):
        outcome = deliver_one_notice(
            notice_id=notice_id,
            now=now,
            config=config,
            post=post,
        )
        counts[outcome] = counts.get(outcome, 0) + 1
    return counts


def recover_outcome_unknown_notice(
    *,
    business_event_key: str,
    explicit_resend: bool,
    now: datetime | None = None,
    post=None,
) -> str:
    """Recover one outcome_unknown notice without creating another business event.

    The existing provider key is looked up first. When the lookup reports that
    Resend already has it, acceptance is recorded and nothing is sent. A new
    provider key is used only for an explicit resend. The old key is kept.
    That send can duplicate if the lookup was wrong. Automatic retry never
    calls this function.
    """

    now = now or timezone.now()
    if post is None:
        post = post_resend_email
    config = notice_delivery_config()
    notice = EmailNotice.objects.get(business_event_key=business_event_key)
    if notice.status != NoticeDeliveryStatus.OUTCOME_UNKNOWN:
        return "refuse"
    if config is None:
        return "not_configured"
    lookup = lookup_resend_acceptance_by_idempotency_key(
        api_key=config.api_key,
        idempotency_key=notice.provider_idempotency_key,
    )
    decision = decide_outcome_unknown_recovery(
        status=notice.status,
        lookup=lookup,
        explicit_resend=explicit_resend,
    )
    if decision.action == "leave_unknown":
        return "left_unknown"
    if decision.action == "refuse":
        return "refuse"
    if decision.action == "record_accepted":
        updated = EmailNotice.objects.filter(
            pk=notice.pk,
            status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
            provider_idempotency_key=notice.provider_idempotency_key,
        ).update(
            status=NoticeDeliveryStatus.ACCEPTED,
            accepted_at=now,
            lease_expires_at=None,
        )
        return "accepted" if updated == 1 else "refuse"

    observed_key = notice.provider_idempotency_key
    new_key = new_provider_idempotency_key()
    token = uuid4()
    with transaction.atomic():
        locked = EmailNotice.objects.select_for_update().get(pk=notice.pk)
        if (
            locked.status != NoticeDeliveryStatus.OUTCOME_UNKNOWN
            or locked.provider_idempotency_key != observed_key
        ):
            return "refuse"
        current_key, retained_keys = rotate_provider_idempotency_key(
            current_key=locked.provider_idempotency_key,
            retained_keys=list(locked.retained_provider_idempotency_keys or []),
            new_key=new_key,
        )
        updated = EmailNotice.objects.filter(
            pk=locked.pk,
            status=NoticeDeliveryStatus.OUTCOME_UNKNOWN,
            provider_idempotency_key=observed_key,
        ).update(
            status=NoticeDeliveryStatus.SENDING,
            provider_idempotency_key=current_key,
            retained_provider_idempotency_keys=retained_keys,
            fencing_token=token,
            lease_expires_at=now + LEASE_DURATION,
            first_claimed_at=now,
        )
        if updated != 1:
            return "refuse"
        payload = copy.deepcopy(locked.payload)

    result = post(config=config, idempotency_key=new_key, payload=payload)
    stored = store_provider_result(
        notice_id=notice.pk,
        fencing_token=token,
        result_kind=result.kind,
        now=now,
    )
    if not stored:
        return "stale"
    if result.kind == ProviderResultKind.ACCEPTED:
        return "accepted"
    if result.kind == ProviderResultKind.REJECTED:
        return "failed"
    return "ambiguous"
