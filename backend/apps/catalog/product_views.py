"""Thin DRF views for public products, vendor proposals, and platform product moderation."""

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission, IsVendorMemberWithPermission

from .models import ModerationStatus
from .product_serializers import (
    AdminProductReadSerializer,
    ProductMediaManageSerializer,
    ProductMediaUpdateSerializer,
    ProductMediaUploadSerializer,
    ProductModerateSerializer,
    ProductVariantManageSerializer,
    ProductVariantWriteSerializer,
    ProductWriteSerializer,
    PublicProductDetailSerializer,
    PublicProductListSerializer,
    VendorProposalReadSerializer,
)
from .product_services import (
    add_product_variant,
    create_admin_product,
    create_vendor_product_proposal,
    delete_product_media,
    delete_product_variant,
    moderate_product,
    submit_vendor_product_proposal,
    update_admin_product,
    update_product_media,
    update_product_variant,
    update_vendor_product_proposal,
    upload_product_media,
)
from .selectors import (
    get_admin_product,
    get_public_product_by_slug,
    get_vendor_product_proposal,
    list_admin_products,
    list_public_products,
    list_vendor_product_proposals,
    search_canonical_products_for_vendor,
)
from .services import CatalogServiceError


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


def _paginate_and_respond(view, request, queryset, serializer_cls):
    paginator = api_settings.DEFAULT_PAGINATION_CLASS()
    page = paginator.paginate_queryset(queryset, request, view=view)
    serializer = serializer_cls(
        page if page is not None else queryset,
        many=True,
        context={"language": request.LANGUAGE_CODE},
    )
    if page is not None:
        return paginator.get_paginated_response(serializer.data)
    return Response({"results": serializer.data}, status=status.HTTP_200_OK)


class PublicProductListView(APIView):
    """Publicly list published products with search, category, attribute & price filters."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        from decimal import Decimal, InvalidOperation

        min_price = request.query_params.get("min_price")
        max_price = request.query_params.get("max_price")
        parsed_min = None
        parsed_max = None
        try:
            if min_price not in (None, ""):
                parsed_min = Decimal(min_price)
            if max_price not in (None, ""):
                parsed_max = Decimal(max_price)
        except InvalidOperation, ValueError:
            return Response(
                {
                    "error": {
                        "code": "invalid_price_filter",
                        "message": "min_price and max_price must be valid decimal numbers.",
                        "details": {},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        attr_filters = {}
        for key, value in request.query_params.items():
            if key.startswith("attr.") and len(key) > 5:
                attr_filters[key[5:]] = value

        in_stock = request.query_params.get("in_stock", "").lower() == "true"
        qs = list_public_products(
            category_slug=request.query_params.get("category"),
            brand_slug=request.query_params.get("brand"),
            query=request.query_params.get("q"),
            min_price=parsed_min,
            max_price=parsed_max,
            in_stock=in_stock,
            attr_filters=attr_filters,
            sort=request.query_params.get("sort"),
        )
        return _paginate_and_respond(self, request, qs, PublicProductListSerializer)


class PublicProductDetailView(APIView):
    """Publicly retrieve one published canonical product with specs, variants, and media."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, slug):
        product = get_public_product_by_slug(slug)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = PublicProductDetailSerializer(
            product, context={"language": request.LANGUAGE_CODE}
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class VendorCanonicalProductSearchView(APIView):
    """Search approved canonical products under URL-scoped /api/v1/vendors/{vendor_uuid}/."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid):
        qs = search_canonical_products_for_vendor(
            query=request.query_params.get("q"),
            gtin=request.query_params.get("gtin"),
            category_slug=request.query_params.get("category"),
        )
        return _paginate_and_respond(self, request, qs, PublicProductListSerializer)


class VendorProductProposalListCreateView(APIView):
    """List vendor's product proposals or submit a new DRAFT proposal (never published directly)."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid):
        qs = list_vendor_product_proposals(
            request.vendor, status_filter=request.query_params.get("status")
        )
        return _paginate_and_respond(self, request, qs, VendorProposalReadSerializer)

    def post(self, request, vendor_uuid):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        missing_resp = _missing_fields_response(data, ("category_public_id", "slug", "title"))
        if missing_resp is not None:
            return missing_resp

        data["category"] = data.pop("category_public_id")
        if "brand_public_id" in data:
            data["brand"] = data.pop("brand_public_id")
        data.pop("publish", None)  # Vendors cannot directly publish canonical products

        try:
            product = create_vendor_product_proposal(
                vendor=request.vendor,
                actor=request.user,
                data=data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorProposalReadSerializer(product).data, status=status.HTTP_201_CREATED)


class VendorProductProposalDetailView(APIView):
    """Retrieve or update a vendor-owned DRAFT/CHANGES_REQUESTED product proposal."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid, product_uuid):
        product = get_vendor_product_proposal(request.vendor, product_uuid)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product proposal not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(VendorProposalReadSerializer(product).data, status=status.HTTP_200_OK)

    def patch(self, request, vendor_uuid, product_uuid):
        serializer = ProductWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "category_public_id" in data:
            data["category"] = data.pop("category_public_id")
        if "brand_public_id" in data:
            data["brand"] = data.pop("brand_public_id")
        data.pop("publish", None)
        data.pop("is_active", None)

        try:
            product = update_vendor_product_proposal(
                vendor=request.vendor,
                actor=request.user,
                product_uuid=product_uuid,
                data=data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorProposalReadSerializer(product).data, status=status.HTTP_200_OK)


class VendorProductProposalSubmitView(APIView):
    """Submit a complete vendor product proposal for platform moderation."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def post(self, request, vendor_uuid, product_uuid):
        response_note = ""
        if isinstance(request.data, dict):
            response_note = str(request.data.get("response_note", ""))
        try:
            product = submit_vendor_product_proposal(
                vendor=request.vendor,
                actor=request.user,
                product_uuid=product_uuid,
                response_note=response_note,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorProposalReadSerializer(product).data, status=status.HTTP_200_OK)


class VendorProposalVariantCreateView(APIView):
    """List or add a variant to a vendor's editable product proposal."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid, product_uuid):
        product = get_vendor_product_proposal(request.vendor, product_uuid)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product proposal not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {"results": ProductVariantManageSerializer(product.variants.all(), many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request, vendor_uuid, product_uuid):
        serializer = ProductVariantWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            variant = add_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                data=serializer.validated_data,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            ProductVariantManageSerializer(variant).data, status=status.HTTP_201_CREATED
        )


class VendorProposalVariantDetailView(APIView):
    """Update or delete a variant on a vendor's editable product proposal."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def patch(self, request, vendor_uuid, product_uuid, variant_uuid):
        serializer = ProductVariantWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            variant = update_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                variant_uuid=variant_uuid,
                data=serializer.validated_data,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductVariantManageSerializer(variant).data, status=status.HTTP_200_OK)

    def delete(self, request, vendor_uuid, product_uuid, variant_uuid):
        try:
            delete_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                variant_uuid=variant_uuid,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class VendorProposalMediaUploadView(APIView):
    """List or upload validated image media to a vendor's editable product proposal."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, vendor_uuid, product_uuid):
        product = get_vendor_product_proposal(request.vendor, product_uuid)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product proposal not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {"results": ProductMediaManageSerializer(product.media.all(), many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request, vendor_uuid, product_uuid):
        serializer = ProductMediaUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        data["variant"] = data.pop("variant_public_id", None)
        try:
            media = upload_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                data=data,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductMediaManageSerializer(media).data, status=status.HTTP_201_CREATED)


class VendorProposalMediaDetailView(APIView):
    """Retrieve, update metadata, or delete media on a vendor's editable product proposal."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid, product_uuid, media_uuid):
        product = get_vendor_product_proposal(request.vendor, product_uuid)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product proposal not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        media = product.media.filter(public_id=media_uuid).first()
        if media is None:
            return Response(
                {
                    "error": {
                        "code": "media_not_found",
                        "message": "Product media not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ProductMediaManageSerializer(media).data, status=status.HTTP_200_OK)

    def patch(self, request, vendor_uuid, product_uuid, media_uuid):
        serializer = ProductMediaUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            media = update_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                media_uuid=media_uuid,
                data=serializer.validated_data,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductMediaManageSerializer(media).data, status=status.HTTP_200_OK)

    def delete(self, request, vendor_uuid, product_uuid, media_uuid):
        try:
            delete_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                media_uuid=media_uuid,
                vendor=request.vendor,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminProductListCreateView(APIView):
    """List or create canonical products (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request):
        active_raw = request.query_params.get("is_active")
        is_active = (
            active_raw.lower() == "true"
            if active_raw and active_raw.lower() in {"true", "false"}
            else None
        )
        qs = list_admin_products(
            moderation_status=request.query_params.get("moderation_status"),
            category_uuid=request.query_params.get("category"),
            query=request.query_params.get("q"),
            is_active=is_active,
            proposed_only=request.query_params.get("proposed_only", "").lower() == "true",
        )
        return _paginate_and_respond(self, request, qs, AdminProductReadSerializer)

    def post(self, request):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        missing_resp = _missing_fields_response(data, ("category_public_id", "slug", "title"))
        if missing_resp is not None:
            return missing_resp

        data["category"] = data.pop("category_public_id")
        if "brand_public_id" in data:
            data["brand"] = data.pop("brand_public_id")
        publish = bool(data.pop("publish", False))

        try:
            product = create_admin_product(
                actor=request.user, data=data, publish=publish, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminProductReadSerializer(product).data, status=status.HTTP_201_CREATED)


class AdminProductDetailView(APIView):
    """Retrieve or update a canonical product (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def get(self, request, product_uuid):
        product = get_admin_product(product_uuid)
        if product is None:
            return Response(
                {
                    "error": {
                        "code": "product_not_found",
                        "message": "Product not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminProductReadSerializer(product).data, status=status.HTTP_200_OK)

    def patch(self, request, product_uuid):
        serializer = ProductWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "category_public_id" in data:
            data["category"] = data.pop("category_public_id")
        if "brand_public_id" in data:
            data["brand"] = data.pop("brand_public_id")
        data.pop("publish", None)
        data.pop("default_variant_attributes", None)
        try:
            product = update_admin_product(
                actor=request.user, product_uuid=product_uuid, data=data, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminProductReadSerializer(product).data, status=status.HTTP_200_OK)


class AdminProductVariantCreateView(APIView):
    """Add a canonical ProductVariant (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def post(self, request, product_uuid):
        serializer = ProductVariantWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            variant = add_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(
            ProductVariantManageSerializer(variant).data, status=status.HTTP_201_CREATED
        )


class AdminProductVariantDetailView(APIView):
    """Update or remove a canonical ProductVariant (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def patch(self, request, product_uuid, variant_uuid):
        serializer = ProductVariantWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            variant = update_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                variant_uuid=variant_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductVariantManageSerializer(variant).data, status=status.HTTP_200_OK)

    def delete(self, request, product_uuid, variant_uuid):
        try:
            delete_product_variant(
                actor=request.user,
                product_uuid=product_uuid,
                variant_uuid=variant_uuid,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminProductMediaCreateView(APIView):
    """Upload media for a canonical Product or ProductVariant (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, product_uuid):
        serializer = ProductMediaUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        data["variant"] = data.pop("variant_public_id", None)
        try:
            media = upload_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                data=data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductMediaManageSerializer(media).data, status=status.HTTP_201_CREATED)


class AdminProductMediaDetailView(APIView):
    """Update or delete ProductMedia (platform.catalog.manage)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.manage"

    def patch(self, request, product_uuid, media_uuid):
        serializer = ProductMediaUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            media = update_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                media_uuid=media_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(ProductMediaManageSerializer(media).data, status=status.HTTP_200_OK)

    def delete(self, request, product_uuid, media_uuid):
        try:
            delete_product_media(
                actor=request.user,
                product_uuid=product_uuid,
                media_uuid=media_uuid,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminModerationQueueView(APIView):
    """List pending product proposals for platform moderation (platform.catalog.moderate)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.moderate"

    def get(self, request):
        target_status = request.query_params.get("status", ModerationStatus.PENDING_REVIEW)
        qs = list_admin_products(moderation_status=target_status)
        return _paginate_and_respond(self, request, qs, AdminProductReadSerializer)


class AdminProductModerateView(APIView):
    """Approve, request changes, reject, suspend, or merge canonical product proposals."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.moderate"

    def post(self, request, product_uuid):
        serializer = ProductModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            product = moderate_product(
                admin_user=request.user,
                product_uuid=product_uuid,
                request=request,
                **serializer.validated_data,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(AdminProductReadSerializer(product).data, status=status.HTTP_200_OK)
