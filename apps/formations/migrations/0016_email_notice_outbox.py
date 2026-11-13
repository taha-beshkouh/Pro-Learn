import uuid

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("formations", "0015_system_formation_actor"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EmailNotice",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "event_type",
                    models.CharField(
                        choices=[
                            ("ready_check_seated", "Ready Check seated"),
                            ("project_started", "Project started"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "business_event_key",
                    models.CharField(max_length=200, unique=True),
                ),
                (
                    "provider_idempotency_key",
                    models.CharField(max_length=64, unique=True),
                ),
                (
                    "retained_provider_idempotency_keys",
                    models.JSONField(blank=True, default=list),
                ),
                ("fencing_token", models.UUIDField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("sending", "Sending"),
                            ("accepted", "Accepted"),
                            ("failed", "Failed"),
                            ("cancelled", "Cancelled"),
                            ("outcome_unknown", "Outcome unknown"),
                        ],
                        default="pending",
                        max_length=32,
                    ),
                ),
                ("payload", models.JSONField()),
                ("first_claimed_at", models.DateTimeField(blank=True, null=True)),
                ("lease_expires_at", models.DateTimeField(blank=True, null=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now,
                        editable=False,
                    ),
                ),
                (
                    "project_run",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="email_notices",
                        to="formations.projectrun",
                    ),
                ),
                (
                    "ready_check",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="email_notices",
                        to="formations.readycheck",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="email_notices",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["created_at", "id"],
                "indexes": [
                    models.Index(
                        fields=["status", "lease_expires_at"],
                        name="formations_notice_due_idx",
                    )
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("event_type__in", ["ready_check_seated", "project_started"])
                        ),
                        name="formations_notice_event_known",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                [
                                    "pending",
                                    "sending",
                                    "accepted",
                                    "failed",
                                    "cancelled",
                                    "outcome_unknown",
                                ],
                            )
                        ),
                        name="formations_notice_status_known",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("event_type", "ready_check_seated"),
                                ("project_run__isnull", True),
                                ("ready_check__isnull", False),
                            ),
                            models.Q(
                                ("event_type", "project_started"),
                                ("project_run__isnull", False),
                                ("ready_check__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="formations_notice_target_match",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "sending"), _negated=True),
                            models.Q(
                                ("fencing_token__isnull", False),
                                ("first_claimed_at__isnull", False),
                                ("lease_expires_at__isnull", False),
                                ("status", "sending"),
                            ),
                            _connector="OR",
                        ),
                        name="formations_notice_send_lease",
                    ),
                ],
            },
        ),
    ]
