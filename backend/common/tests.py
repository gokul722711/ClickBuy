"""Tests for ClickBuy foundation health endpoint."""

from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIClient


class HealthCheckViewTests(SimpleTestCase):
    """Verify /api/v1/health/ database and broker checks without requiring live services."""

    def setUp(self):
        self.client = APIClient()
        self.url = reverse("api-health")

    @patch("common.views.check_broker", return_value=True)
    @patch("common.views.check_database", return_value=None)
    def test_health_returns_200_when_database_and_broker_are_connected(
        self, mock_db, mock_broker
    ):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "database": "connected", "broker": "connected"},
        )
        mock_db.assert_called_once()
        mock_broker.assert_called_once()

    @patch("common.views.check_broker", return_value=False)
    @patch("common.views.check_database", return_value=None)
    def test_health_returns_200_when_database_is_connected_and_broker_unavailable(
        self, mock_db, mock_broker
    ):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "database": "connected", "broker": "unavailable"},
        )

    @patch("common.views.check_broker", return_value=True)
    @patch("common.views.check_database", side_effect=DatabaseError("db down"))
    def test_health_returns_503_when_database_fails(self, mock_db, mock_broker):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "error", "database": "unavailable", "broker": "connected"},
        )
