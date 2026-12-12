"""Configurable order policy helpers isolating open PRD decisions (P-01, P-05, P-06, P-07)."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone


def get_return_window_days():
    """Return configurable post-delivery return eligibility window in days (open P-05)."""
    return int(getattr(settings, "CLICKBUY_DEFAULT_RETURN_WINDOW_DAYS", 14))


def is_within_return_window(vendor_order, *, now=None):
    """Check whether a delivered VendorOrder is still within the configured return window."""
    reference_time = now or timezone.now()
    if vendor_order.delivered_at is None:
        return True
    deadline = vendor_order.delivered_at + timedelta(days=get_return_window_days())
    return reference_time <= deadline


def calculate_order_financials(subtotal, *, vendor_groups=None):
    """
    Policy boundary for order tax & shipping charge calculations (open P-01, P-06, P-07).

    In Phase 4 baseline (pre-commission/settlement & pre-tax-policy resolution), shipping and tax
    preserve the validated CheckoutSubmission amounts without inventing arbitrary fees.
    """
    return {
        "subtotal_amount": subtotal,
        "shipping_amount": getattr(settings, "CLICKBUY_FLAT_SHIPPING_AMOUNT", subtotal * 0),
        "tax_amount": getattr(settings, "CLICKBUY_FLAT_TAX_AMOUNT", subtotal * 0),
    }
