"""Health and readiness endpoints for ClickBuy."""

import redis
from django.conf import settings
from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def check_database():
    """Execute a lightweight query against the default PostgreSQL connection."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1;")
        cursor.fetchone()


def check_broker():
    """Check Valkey/Redis broker reachability without mutating state."""
    client = redis.Redis.from_url(
        settings.CELERY_BROKER_URL,
        socket_connect_timeout=1,
        socket_timeout=1,
    )
    return bool(client.ping())


class HealthCheckView(APIView):
    """Verify API process and PostgreSQL database connectivity."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Return 200 when PostgreSQL responds, or 503 when database connectivity fails."""
        db_status = "connected"
        http_status = status.HTTP_200_OK
        overall_status = "ok"

        try:
            check_database()
        except DatabaseError:
            db_status = "unavailable"
            overall_status = "error"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        broker_status = "connected"
        try:
            if not check_broker():
                broker_status = "unavailable"
        except redis.RedisError:
            broker_status = "unavailable"

        return Response(
            {
                "status": overall_status,
                "database": db_status,
                "broker": broker_status,
            },
            status=http_status,
        )
