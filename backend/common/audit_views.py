"""Views and serializers for platform i18n configuration and admin audit logs."""

from django.conf import settings
from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .dates import parse_boundary_datetime
from .models import AuditLog
from .permissions import HasPlatformPermission


class I18nConfigView(APIView):
    """Return supported languages, currencies, countries, time zones, and detected language."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        languages = [
            {"code": code, "name": str(name)}
            for code, name in getattr(settings, "LANGUAGES", [("en", "English")])
        ]
        currencies = [
            {"code": code, "name": str(name)}
            for code, name in getattr(
                settings, "CLICKBUY_SUPPORTED_CURRENCIES", [("INR", "Indian Rupee")]
            )
        ]
        countries = [
            {"code": code, "name": str(name)}
            for code, name in getattr(
                settings, "CLICKBUY_SUPPORTED_COUNTRIES", [("IN", "India")]
            )
        ]
        time_zones = list(getattr(settings, "CLICKBUY_SUPPORTED_TIME_ZONES", [settings.TIME_ZONE]))

        supported_codes = {item["code"] for item in languages}
        detected = (getattr(request, "LANGUAGE_CODE", "") or settings.LANGUAGE_CODE).split("-")[0]
        resolved_language = detected if detected in supported_codes else settings.LANGUAGE_CODE

        return Response(
            {
                "default_language": settings.LANGUAGE_CODE,
                "detected_language": resolved_language,
                "default_currency": getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR"),
                "default_country": getattr(settings, "CLICKBUY_DEFAULT_COUNTRY", "IN"),
                "default_time_zone": settings.TIME_ZONE,
                "languages": languages,
                "currencies": currencies,
                "countries": countries,
                "time_zones": time_zones,
            },
            status=status.HTTP_200_OK,
        )


class AuditLogSerializer(serializers.ModelSerializer):
    """Safe read representation of immutable AuditLog records."""

    actor_public_id = serializers.UUIDField(source="actor.public_id", read_only=True, default=None)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = (
            "public_id",
            "actor_public_id",
            "actor_email",
            "action",
            "target_type",
            "target_id",
            "changes",
            "ip_address",
            "created_at",
        )
        read_only_fields = fields


class AdminAuditLogListView(APIView):
    """Query platform audit logs (gated strictly by platform.audit.view)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.audit.view"

    def get(self, request):
        from rest_framework.settings import api_settings

        queryset = AuditLog.objects.select_related("actor").all()
        action = request.query_params.get("action")
        target_type = request.query_params.get("target_type")
        target_id = request.query_params.get("target_id")
        actor_email = request.query_params.get("actor_email")
        query = request.query_params.get("q")
        created_after = request.query_params.get("created_after")
        created_before = request.query_params.get("created_before")

        if action:
            queryset = queryset.filter(action=action)
        if target_type:
            queryset = queryset.filter(target_type=target_type)
        if target_id:
            queryset = queryset.filter(target_id=target_id)
        if actor_email:
            queryset = queryset.filter(actor__email__icontains=actor_email.strip())
        if query:
            cleaned = query.strip()
            if cleaned:
                queryset = queryset.filter(
                    Q(action__icontains=cleaned)
                    | Q(target_type__icontains=cleaned)
                    | Q(target_id__icontains=cleaned)
                    | Q(actor__email__icontains=cleaned)
                )
        if ca := parse_boundary_datetime(created_after, end_of_day=False):
            queryset = queryset.filter(created_at__gte=ca)
        if cb := parse_boundary_datetime(created_before, end_of_day=True):
            queryset = queryset.filter(created_at__lte=cb)

        paginator_class = api_settings.DEFAULT_PAGINATION_CLASS
        paginator = paginator_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AuditLogSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)
