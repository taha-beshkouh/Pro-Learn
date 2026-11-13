"""Human recovery for one outcome_unknown email notice.

Look up the existing provider idempotency key at Resend first. Resend
documents sending with that key, and retrieving an email by Resend's own
email id. It does not document a lookup by the client idempotency key, so
the lookup result stays unavailable until that API exists. If a lookup
reports that Resend already has the key, record acceptance and do not send.

Without --resend, the row stays outcome_unknown when the lookup does not
prove acceptance. With --resend, an explicit recovery send uses a new
provider key and keeps the old key. That send can duplicate if the lookup
was wrong. It does not create a second business event.

This command is not run by the five-minute scheduler.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.formations.models import EmailNotice
from apps.formations.notice_delivery import recover_outcome_unknown_notice


class Command(BaseCommand):
    help = (
        "Recover one outcome_unknown email notice. Look up the existing "
        "provider idempotency key at Resend first. If Resend already has it, "
        "record acceptance and do not send. Without --resend, leave the row "
        "outcome_unknown when acceptance is not proven. With --resend, send "
        "once with a new provider key and keep the old key. That explicit "
        "send can duplicate if the lookup was wrong. It does not create a "
        "second business event. This command is not on the five-minute schedule."
    )

    def add_arguments(self, parser):
        parser.add_argument("--business-event-key", required=True)
        parser.add_argument(
            "--resend",
            action="store_true",
            help=(
                "Explicit recovery send with a new provider idempotency key. "
                "The old key is kept. This can duplicate if the lookup was wrong. "
                "It does not create a second business event."
            ),
        )

    def handle(self, *args, **options):
        try:
            result = recover_outcome_unknown_notice(
                business_event_key=options["business_event_key"],
                explicit_resend=options["resend"],
            )
        except EmailNotice.DoesNotExist as exc:
            raise CommandError("No email notice has that business event key.") from exc
        self.stdout.write(result)
