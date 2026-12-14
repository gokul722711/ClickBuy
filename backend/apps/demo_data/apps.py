from django.apps import AppConfig


class DemoDataConfig(AppConfig):
    """App configuration for demo data provenance and taxonomy tooling."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.demo_data"
