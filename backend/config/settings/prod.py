"""Production settings for ClickBuy."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import parse_database_url

DEBUG = False

if not os.environ.get("DJANGO_SECRET_KEY", "").strip():
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")

_prod_database_url = os.environ.get("DATABASE_URL", "").strip()
if not _prod_database_url:
    raise ImproperlyConfigured("DATABASE_URL must be set in production.")

DATABASES = {
    "default": parse_database_url(_prod_database_url),
}

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
