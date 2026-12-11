"""Localization helpers for JSONB locale maps (R-04)."""

from django.conf import settings


def resolve_locale_value(locale_map, language=None, fallback=""):
    """Resolve a localized string from a JSONB locale map with default-language fallback."""
    if not isinstance(locale_map, dict) or not locale_map:
        return fallback

    default_lang = getattr(settings, "LANGUAGE_CODE", "en")
    requested = (language or default_lang).split("-")[0].lower()

    for key in (requested, default_lang, "en"):
        value = locale_map.get(key)
        if isinstance(value, str) and value.strip():
            return value

    for value in locale_map.values():
        if isinstance(value, str) and value.strip():
            return value

    return fallback
