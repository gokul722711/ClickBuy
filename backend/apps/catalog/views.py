"""Thin DRF views for public category/attribute discovery and platform taxonomy management."""

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission

from .selectors import (
    build_category_tree,
    get_attribute_by_uuid,
    get_brand_by_uuid,
    get_category_by_slug,
    get_category_by_uuid,
    get_effective_category_attributes,
    list_admin_attributes,
    list_brands,
    list_categories,
)
from .serializers import (
    AdminAttributeOptionSerializer,
    AdminBrandSerializer,
    AdminCategoryAttributeReadSerializer,
    AdminCategoryAttributeWriteSerializer,
    AdminCategoryReadSerializer,
    AdminCategoryWriteSerializer,
    BrandPublicSerializer,
    serialize_effective_attribute,
)
from .services import (
    CatalogServiceError,
    create_attribute_option,
    create_brand,
    create_category,
    create_category_attribute,
    delete_attribute_option,
    delete_brand,
    delete_category,
    delete_category_attribute,
    update_attribute_option,
    update_brand,
    update_category,
    update_category_attribute,
)


def _service_error_response(exc):
    return Response(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
        status=exc.status_code,
    )


def _missing_fields_response(data, required_fields):
    missing = [f for f in required_fields if f not in data]
    if not missing:
        return None
    return Response(
        {
            "error": {
                "code": "validation_error",
                "message": "Missing required fields.",
                "details": {field: ["This field is required."] for field in missing},
            }
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


class PublicCategoryTreeView(APIView):
    """Return active localized hierarchical category tree."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        categories = list(list_categories(active_only=True))
        tree = build_category_tree(categories, language=request.LANGUAGE_CODE)
        return Response({"results": tree}, status=status.HTTP_200_OK)


class PublicCategoryAttributeListView(APIView):
    """Return resolved effective (direct + inherited) attributes for a category."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, slug):
        category = get_category_by_slug(slug, active_only=True)
        if category is None:
            return Response(
                {
                    "error": {
                        "code": "category_not_found",
                        "message": "Category not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        effective = get_effective_category_attributes(category, active_only=True)
        return Response(
            {
                "category": {
                    "public_id": str(category.public_id),
                    "slug": category.slug,
                    "path": category.path,
                    "name": category.get_localized_name(request.LANGUAGE_CODE),
                },
                "results": [
                    serialize_effective_attribute(entry, language=request.LANGUAGE_CODE)
                    for entry in effective
                ],
            },
            status=status.HTTP_200_OK,
        )


class PublicBrandListView(APIView):
    """Return active canonical platform brands."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        brands = list_brands(active_only=True)
        serializer = BrandPublicSerializer(
            brands, many=True, context={"language": request.LANGUAGE_CODE}
        )
        return Response({"results": serializer.data}, status=status.HTTP_200_OK)


class AdminCategoryListCreateView(APIView):
    """List or create categories (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request):
        categories = list_categories(active_only=False)
        return Response(
            {"results": AdminCategoryReadSerializer(categories, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = AdminCategoryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        missing_resp = _missing_fields_response(data, ("slug", "name"))
        if missing_resp is not None:
            return missing_resp
        data["parent"] = data.pop("parent_public_id", None)
        try:
            category = create_category(actor=request.user, data=data, request=request)
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            AdminCategoryReadSerializer(category).data, status=status.HTTP_201_CREATED
        )


class AdminCategoryDetailView(APIView):
    """Retrieve, update, or delete a category (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request, category_uuid):
        category = get_category_by_uuid(category_uuid)
        if category is None:
            return Response(
                {
                    "error": {
                        "code": "category_not_found",
                        "message": "Category not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminCategoryReadSerializer(category).data, status=status.HTTP_200_OK)

    def patch(self, request, category_uuid):
        serializer = AdminCategoryWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "parent_public_id" in data:
            data["parent"] = data.pop("parent_public_id")
        try:
            category = update_category(
                actor=request.user,
                category_uuid=category_uuid,
                data=data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminCategoryReadSerializer(category).data, status=status.HTTP_200_OK)

    def delete(self, request, category_uuid):
        try:
            delete_category(actor=request.user, category_uuid=category_uuid, request=request)
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminCategoryEffectiveAttributesView(APIView):
    """Retrieve effective inherited attributes for any category, including inactive ones."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request, category_uuid):
        category = get_category_by_uuid(category_uuid)
        if category is None:
            return Response(
                {
                    "error": {
                        "code": "category_not_found",
                        "message": "Category not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        include_inactive = request.query_params.get("include_inactive", "true").lower() != "false"
        effective = get_effective_category_attributes(category, active_only=not include_inactive)
        return Response(
            {
                "category": {
                    "public_id": str(category.public_id),
                    "slug": category.slug,
                    "path": category.path,
                    "is_active": category.is_active,
                    "name": category.get_localized_name(request.LANGUAGE_CODE),
                },
                "results": [
                    serialize_effective_attribute(entry, language=request.LANGUAGE_CODE)
                    for entry in effective
                ],
            },
            status=status.HTTP_200_OK,
        )


class AdminBrandListCreateView(APIView):
    """List or create canonical brands (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request):
        brands = list_brands(active_only=False)
        return Response(
            {"results": AdminBrandSerializer(brands, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = AdminBrandSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            brand = create_brand(
                actor=request.user, data=serializer.validated_data, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminBrandSerializer(brand).data, status=status.HTTP_201_CREATED)


class AdminBrandDetailView(APIView):
    """Retrieve, update, or delete a canonical brand (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request, brand_uuid):
        brand = get_brand_by_uuid(brand_uuid)
        if brand is None:
            return Response(
                {
                    "error": {
                        "code": "brand_not_found",
                        "message": "Brand not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminBrandSerializer(brand).data, status=status.HTTP_200_OK)

    def patch(self, request, brand_uuid):
        brand = get_brand_by_uuid(brand_uuid)
        if brand is None:
            return Response(
                {
                    "error": {
                        "code": "brand_not_found",
                        "message": "Brand not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = AdminBrandSerializer(brand, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_brand(
                actor=request.user,
                brand_uuid=brand_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminBrandSerializer(updated).data, status=status.HTTP_200_OK)

    def delete(self, request, brand_uuid):
        try:
            delete_brand(actor=request.user, brand_uuid=brand_uuid, request=request)
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminCategoryAttributeListCreateView(APIView):
    """List or create configurable category attributes (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request):
        attrs = list_admin_attributes(category_uuid=request.query_params.get("category"))
        return Response(
            {"results": AdminCategoryAttributeReadSerializer(attrs, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = AdminCategoryAttributeWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        missing_resp = _missing_fields_response(
            data, ("category_public_id", "code", "labels", "data_type")
        )
        if missing_resp is not None:
            return missing_resp
        category = data.pop("category_public_id")
        try:
            attribute = create_category_attribute(
                actor=request.user, category=category, data=data, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            AdminCategoryAttributeReadSerializer(attribute).data,
            status=status.HTTP_201_CREATED,
        )


class AdminCategoryAttributeDetailView(APIView):
    """Retrieve, update, or delete a category attribute (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request, attribute_uuid):
        attribute = get_attribute_by_uuid(attribute_uuid)
        if attribute is None:
            return Response(
                {
                    "error": {
                        "code": "attribute_not_found",
                        "message": "Category attribute not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            AdminCategoryAttributeReadSerializer(attribute).data, status=status.HTTP_200_OK
        )

    def patch(self, request, attribute_uuid):
        serializer = AdminCategoryAttributeWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        data.pop("category_public_id", None)
        data.pop("code", None)
        try:
            attribute = update_category_attribute(
                actor=request.user,
                attribute_uuid=attribute_uuid,
                data=data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            AdminCategoryAttributeReadSerializer(attribute).data, status=status.HTTP_200_OK
        )

    def delete(self, request, attribute_uuid):
        try:
            delete_category_attribute(
                actor=request.user, attribute_uuid=attribute_uuid, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminAttributeOptionCreateView(APIView):
    """Add an allowed option to a select/multi_select CategoryAttribute."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def post(self, request, attribute_uuid):
        serializer = AdminAttributeOptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            option = create_attribute_option(
                actor=request.user,
                attribute_uuid=attribute_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            AdminAttributeOptionSerializer(option).data, status=status.HTTP_201_CREATED
        )


class AdminAttributeOptionDetailView(APIView):
    """Update or delete an AttributeOption."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def patch(self, request, attribute_uuid, option_uuid):
        serializer = AdminAttributeOptionSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            option = update_attribute_option(
                actor=request.user,
                attribute_uuid=attribute_uuid,
                option_uuid=option_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminAttributeOptionSerializer(option).data, status=status.HTTP_200_OK)

    def delete(self, request, attribute_uuid, option_uuid):
        try:
            delete_attribute_option(
                actor=request.user,
                attribute_uuid=attribute_uuid,
                option_uuid=option_uuid,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)
