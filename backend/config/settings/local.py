"""Local development settings for ClickBuy."""

from .base import *  # noqa: F403
from .base import parse_database_url

DEBUG = True
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
THROTTLE_FAIL_OPEN = True

if not DATABASES:  # noqa: F405
    DATABASES = {
        "default": parse_database_url(
            "postgres://clickbuy:clickbuy_dev@127.0.0.1:5432/clickbuy"
        )
    }
