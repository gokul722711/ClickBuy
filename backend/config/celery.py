"""Celery application configuration using Valkey/Redis as broker."""

import os

from celery import Celery

from config.env import load_env_file

load_env_file()
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

app = Celery("clickbuy")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
