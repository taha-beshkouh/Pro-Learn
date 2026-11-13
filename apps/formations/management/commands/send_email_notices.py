"""Send stored email notices. Do not roll back seating or ProjectRun creation.

The operating system scheduler should run this command every 5 minutes.
It is not Celery, and it is not a thread inside gunicorn.
Do not add Celery, a gunicorn background thread, a Dockerfile entry, or a
production crontab in this repository for it.

RESEND_API_KEY, NOTICE_FROM_ADDRESS, and NOTICE_SITE_URL are read from the
process environment only. If any of them is unset, this command does not call
Resend and does not mark a notice failed or outcome_unknown.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.formations.notice_delivery import deliver_due_notices, notice_delivery_config


class Command(BaseCommand):
    """Send stored email notices. Do not roll back seating or ProjectRun creation.

    The operating system scheduler should run this command every 5 minutes.
    It is not Celery, and it is not a thread inside gunicorn.
    Do not add Celery, a gunicorn background thread, a Dockerfile entry, or a
    production crontab in this repository for it.
    """

    help = (
        "Send stored Ready Check seated notices and project-start notices. "
        "The operating system scheduler should run this command every 5 minutes. "
        "It is not Celery and it is not a gunicorn thread. A send failure does "
        "not change seating or ProjectRun rows. If RESEND_API_KEY, "
        "NOTICE_FROM_ADDRESS, or NOTICE_SITE_URL is unset, the command does not "
        "call Resend and leaves pending notices pending. Notice wording is not "
        "stored on the row. Resend acceptance is not inbox delivery."
    )

    def handle(self, *args, **options):
        config = notice_delivery_config()
        if config is None:
            self.stdout.write(
                "RESEND_API_KEY, NOTICE_FROM_ADDRESS, or NOTICE_SITE_URL is unset. "
                "No provider call was made. Pending notices were left pending."
            )
            return
        counts = deliver_due_notices(now=timezone.now(), config=config)
        self.stdout.write(
            "Accepted {accepted}. Failed {failed}. Cancelled {cancelled}. "
            "Ambiguous {ambiguous}. Outcome unknown {outcome_unknown}.".format(**counts)
        )
