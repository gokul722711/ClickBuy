"""Shared date/datetime query parameter parsing utilities."""

from datetime import datetime, time

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime


def parse_boundary_datetime(raw_val, *, end_of_day=False):
    """Parse an ISO date or datetime query string into a timezone-aware datetime boundary."""
    if not raw_val:
        return None
    cleaned = str(raw_val).strip()
    dt = parse_datetime(cleaned)
    if dt is not None:
        return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
    parsed_date = parse_date(cleaned)
    if parsed_date is None:
        return None
    boundary_time = time(23, 59, 59, 999999) if end_of_day else time(0, 0, 0)
    return timezone.make_aware(datetime.combine(parsed_date, boundary_time))
