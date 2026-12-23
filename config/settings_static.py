"""Settings for static Django checks that must never access a database."""

import os

# Asset builds have no runtime secrets. Only this explicitly selected, dummy-DB
# settings module opts into development defaults when no mode was provided.
os.environ.setdefault("DJANGO_DEBUG", "true")

from config.settings import *  # noqa: F403


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.dummy",
    }
}

