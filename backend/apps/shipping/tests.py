"""Tests for Phase 4 vendor shipping profiles, shipment creation, stock commit & manual tracking."""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.orders.models import ParentOrderStatus, VendorOrderStatus
from apps.orders.test_orders import _create_phase4_fixture, _place_multi_vendor_order
from apps.shipping.models import Shipment, ShipmentEvent, ShipmentStatus


class ShippingAndTrackingTests(TestCase):
    """Verify vendor shipping profile CRUD, shipment dispatch, tracking timeline & isolation."""

    def setUp(self):
        self.fix = _create_phase4_fixture("sh-")

    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_shipping_profile_validation_and_shipment_delivery_lifecycle(self):
        va_client = self._client(self.fix["vendor_user_a"])
        prof_url = reverse(
            "vendor-shipping-profile",
            kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
        )

        # Default preview before saving.
        get_resp = va_client.get(prof_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.data["handling_time_days"], 2)

        # Invalid min > max rejected.
        bad_prof = va_client.put(
            prof_url,
            {
                "default_carrier_name": "BlueDart",
                "handling_time_days": 1,
                "estimated_delivery_min_days": 8,
                "estimated_delivery_max_days": 3,
            },
            format="json",
        )
        self.assertEqual(bad_prof.status_code, 400)

        # Valid update saved.
        ok_prof = va_client.put(
            prof_url,
            {
                "default_carrier_name": "BlueDart",
                "handling_time_days": 1,
                "estimated_delivery_min_days": 2,
                "estimated_delivery_max_days": 5,
                "shipping_origin_city": "Bengaluru",
                "shipping_origin_country": "IN",
            },
            format="json",
        )
        self.assertEqual(ok_prof.status_code, 200)
        self.assertEqual(ok_prof.data["default_carrier_name"], "BlueDart")

        order = _place_multi_vendor_order(self.fix, qty_a=2, qty_b=1, key="ship-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])

        # Dispatch shipment -> commits reserved inventory & fills estimated dates from profile.
        ship_resp = va_client.post(
            reverse(
                "vendor-order-shipment-create",
                kwargs={
                    "vendor_uuid": self.fix["vendor_a"].public_id,
                    "vendor_order_uuid": vo_a.public_id,
                },
            ),
            {"carrier_name": "BlueDart", "tracking_number": "BD-TRACK-777"},
            format="json",
        )
        self.assertEqual(ship_resp.status_code, 201)
        self.assertIsNotNone(ship_resp.data["estimated_delivery_start"])
        self.assertIsNotNone(ship_resp.data["estimated_delivery_end"])

        vo_a.refresh_from_db()
        self.assertTrue(vo_a.inventory_committed)
        self.assertEqual(vo_a.status, VendorOrderStatus.SHIPPED)
        self.fix["inv_a"].refresh_from_db()
        self.assertEqual(self.fix["inv_a"].quantity_on_hand, 8)
        self.assertEqual(self.fix["inv_a"].quantity_reserved, 0)

        # Append manual tracking events -> in_transit -> delivered.
        shipment_uuid = ship_resp.data["public_id"]
        evt_url = reverse(
            "vendor-shipment-event-create",
            kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "shipment_uuid": shipment_uuid},
        )
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.IN_TRANSIT, "location": "Hub"}, format="json"
            ).status_code,
            201,
        )
        deliv_resp = va_client.post(
            evt_url, {"status": ShipmentStatus.DELIVERED, "location": "Doorstep"}, format="json"
        )
        self.assertEqual(deliv_resp.status_code, 201)
        vo_a.refresh_from_db()
        self.assertEqual(vo_a.status, VendorOrderStatus.DELIVERED)
        self.assertIsNotNone(vo_a.delivered_at)
        order.refresh_from_db()
        self.assertEqual(order.status, ParentOrderStatus.PARTIALLY_DELIVERED)

        # Terminal guard blocks post-delivery tracking updates.
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.IN_TRANSIT}, format="json"
            ).status_code,
            409,
        )

        # Customer tracking overview returns shipment + 3 events.
        cust_client = self._client(self.fix["buyer"])
        track_resp = cust_client.get(
            reverse("customer-order-shipments", kwargs={"order_uuid": order.public_id})
        )
        self.assertEqual(track_resp.status_code, 200)
        self.assertEqual(len(track_resp.data["shipments"]), 1)
        self.assertEqual(len(track_resp.data["shipments"][0]["events"]), 3)

        # Cross-vendor isolation: Vendor B gets 404 on Vendor A's shipment under Vendor B route.
        vb_client = self._client(self.fix["vendor_user_b"])
        self.assertEqual(
            vb_client.get(
                reverse(
                    "vendor-shipment-detail",
                    kwargs={
                        "vendor_uuid": self.fix["vendor_b"].public_id,
                        "shipment_uuid": shipment_uuid,
                    },
                )
            ).status_code,
            404,
        )

        # ShipmentEvent append-only immutability check.
        evt = ShipmentEvent.objects.filter(shipment__public_id=shipment_uuid).first()
        evt.location = "Edited"
        with self.assertRaises(ValidationError):
            evt.save()
        self.assertEqual(Shipment.objects.filter(public_id=shipment_uuid).count(), 1)

    def test_order_filters_shipment_filters_patch_event_history_and_role_boundaries(self):
        from django.contrib.auth import get_user_model

        from apps.accounts.models import RBACScope, Role
        from apps.vendors.models import MembershipStatus, VendorMembership

        User = get_user_model()
        order = _place_multi_vendor_order(self.fix, qty_a=1, qty_b=1, key="ship-filt-1")
        vo_a = order.vendor_orders.get(vendor=self.fix["vendor_a"])
        va_client = self._client(self.fix["vendor_user_a"])

        # Vendor sub-order search, payment_status, status, delivery_status, and sort.
        vo_list_url = reverse(
            "vendor-order-list", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
        )
        list_res = va_client.get(
            vo_list_url,
            {
                "q": order.order_number,
                "payment_status": "succeeded",
                "status": "confirmed",
                "delivery_status": "undelivered",
                "sort": "total_desc",
            },
        )
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.json()["count"], 1)

        # Create shipment, update non-terminal tracking URL, test event guards & list.
        ship_url = reverse(
            "vendor-order-shipment-create",
            kwargs={
                "vendor_uuid": self.fix["vendor_a"].public_id,
                "vendor_order_uuid": vo_a.public_id,
            },
        )
        ship = va_client.post(
            ship_url,
            {"carrier_name": "Delhivery", "tracking_number": "DLV-9000"},
            format="json",
        )
        s_uuid = ship.data["public_id"]
        s_detail_url = reverse(
            "vendor-shipment-detail",
            kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "shipment_uuid": s_uuid},
        )
        self.assertEqual(
            va_client.patch(
                s_detail_url,
                {"tracking_url": "https://track.example.com/DLV-9000", "notes": "Updated URL"},
                format="json",
            ).data["tracking_url"],
            "https://track.example.com/DLV-9000",
        )

        # Shipment filtering via list endpoint.
        s_list = va_client.get(
            reverse("vendor-shipment-list", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}),
            {"carrier_name": "delh", "tracking_number": "9000", "q": "DLV-9000"},
        )
        self.assertEqual(s_list.status_code, 200)
        self.assertEqual(s_list.json()["count"], 1)

        # Event transitions: dispatched -> in_transit ok; duplicate/backward rejected (409).
        evt_url = reverse(
            "vendor-shipment-event-create",
            kwargs={"vendor_uuid": self.fix["vendor_a"].public_id, "shipment_uuid": s_uuid},
        )
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.IN_TRANSIT}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.IN_TRANSIT}, format="json"
            ).status_code,
            409,
        )
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.DISPATCHED}, format="json"
            ).status_code,
            409,
        )
        evts_get = va_client.get(evt_url)
        self.assertEqual(evts_get.status_code, 200)
        self.assertEqual(len(evts_get.json()["results"]), 2)

        # Deliver shipment, then ensure terminal PATCH metadata is rejected (409).
        self.assertEqual(
            va_client.post(
                evt_url, {"status": ShipmentStatus.DELIVERED}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            va_client.patch(s_detail_url, {"notes": "After deliver"}, format="json").status_code,
            409,
        )

        # Security boundary: Order Manager cannot touch offers or inventory.
        ord_user = User.objects.create_user(
            email="ordmgr@example.com", password="StrongPassword!2026"
        )
        ord_role, _ = Role.objects.get_or_create(
            code="order_manager",
            defaults={"scope": RBACScope.VENDOR, "name": {"en": "Order Manager"}},
        )
        VendorMembership.objects.create(
            user=ord_user,
            vendor=self.fix["vendor_a"],
            role=ord_role,
            status=MembershipStatus.ACTIVE,
        )
        ord_client = self._client(ord_user)
        self.assertEqual(ord_client.get(vo_list_url).status_code, 200)
        self.assertEqual(
            ord_client.get(
                reverse(
                    "vendor-offer-list-create",
                    kwargs={"vendor_uuid": self.fix["vendor_a"].public_id},
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            ord_client.get(
                reverse(
                    "vendor-inventory-list", kwargs={"vendor_uuid": self.fix["vendor_a"].public_id}
                )
            ).status_code,
            403,
        )
