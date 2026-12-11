from django.apps import AppConfig


class CommonConfig(AppConfig):
    """App configuration for shared ClickBuy utilities."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "common"
