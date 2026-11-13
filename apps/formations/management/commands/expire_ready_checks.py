"""Record Ready Check expiry without choosing a replacement.

The operating system scheduler should run this command every 5 minutes.
Do not add Celery, a gunicorn background thread, a Dockerfile entry, or a
production crontab in this repository for it.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.formations.models import ReadyCheck, ReadyCheckStatus


class Command(BaseCommand):
    """Record Ready Check expiry without choosing a replacement.

    The operating system scheduler should run this command every 5 minutes.
    Do not add Celery, a gunicorn background thread, a Dockerfile entry, or a
    production crontab in this repository for it.
    """

    help = (
        "Mark current pending Ready Checks at or past expires_at as EXPIRED. "
        "Confirmed Ready Checks are not changed. This command does not choose "
        "the next person and does not start a team. The operating system "
        "scheduler should run it every 5 minutes."
    )

    def handle(self, *args, **options):
        now = timezone.now()
        updated = ReadyCheck.objects.filter(
            is_current=True,
            status=ReadyCheckStatus.PENDING,
            expires_at__lte=now,
        ).update(status=ReadyCheckStatus.EXPIRED)
        self.stdout.write(f"Expired {updated} ready check(s).")
