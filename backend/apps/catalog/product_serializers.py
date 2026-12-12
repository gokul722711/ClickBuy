"""Serializers for canonical Product, ProductVariant, ProductMedia, and Moderation APIs."""

from rest_framework import serializers

from .models import (
    Brand,
    CatalogModerationLog,
    Category,
    Product,
    ProductMedia,
    ProductVariant,
    VendorOffer,
)
from .serializers import _require_non_empty_locale_map


class PublicOfferSerializer(serializers.ModelSerializer):
    """Customer-facing representation of an eligible active vendor offer."""

    variant_public_id = serializers.UUIDField(
        source="product_variant.public_id", read_only=True
    )
    vendor = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = VendorOffer
        fields = (
            "public_id",
            "variant_public_id",
            "vendor",
            "vendor_sku",
            "price",
            "compare_at_price",
            "currency",
            "handling_time_days",
            "min_order_qty",
            "max_order_qty",
            "available_quantity",
            "in_stock",
        )
        read_only_fields = fields

    def get_vendor(self, obj):
        return {
            "public_id": str(obj.vendor.public_id),
            "name": obj.vendor.name,
            "slug": obj.vendor.slug,
        }

    def get_available_quantity(self, obj):
        inv = getattr(obj, "inventory", None)
        return inv.quantity_available if inv is not None else 0

    def get_in_stock(self, obj):
        return self.get_available_quantity(obj) > 0


class PublicProductMediaSerializer(serializers.ModelSerializer):
    """Customer-facing public product/variant image serializer."""

    alt_text = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    variant_public_id = serializers.UUIDField(
        source="variant.public_id", read_only=True, allow_null=True
    )

    class Meta:
        model = ProductMedia
        fields = (
            "public_id",
            "variant_public_id",
            "image_url",
            "alt_text",
            "is_primary",
            "display_order",
        )
        read_only_fields = fields

    def get_alt_text(self, obj):
        return obj.get_localized_alt_text(self.context.get("language"))

    def get_image_url(self, obj):
        return obj.image.url if obj.image else None


class PublicProductVariantSerializer(serializers.ModelSerializer):
    """Customer-facing canonical product variant serializer."""

    title_suffix = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = (
            "public_id",
            "sku_code",
            "title_suffix",
            "variant_attributes",
            "gtin",
            "is_default",
        )
        read_only_fields = fields

    def get_title_suffix(self, obj):
        return obj.get_localized_title_suffix(self.context.get("language"))


class PublicProductListSerializer(serializers.ModelSerializer):
    """Customer-facing summary serializer for published canonical products."""

    title = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()
    category_slug = serializers.SlugField(source="category.slug", read_only=True)
    category_name = serializers.SerializerMethodField()
    brand_slug = serializers.SlugField(source="brand.slug", read_only=True, allow_null=True)
    brand_name = serializers.SerializerMethodField()
    primary_media = serializers.SerializerMethodField()
    variant_count = serializers.SerializerMethodField()
    min_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    max_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    active_offer_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "public_id",
            "slug",
            "title",
            "short_description",
            "category_slug",
            "category_name",
            "brand_slug",
            "brand_name",
            "primary_media",
            "variant_count",
            "min_price",
            "max_price",
            "active_offer_count",
            "published_at",
        )
        read_only_fields = fields

    def get_title(self, obj):
        return obj.get_localized_title(self.context.get("language"))

    def get_short_description(self, obj):
        return obj.get_localized_short_description(self.context.get("language"))

    def get_category_name(self, obj):
        return obj.category.get_localized_name(self.context.get("language"))

    def get_brand_name(self, obj):
        return obj.brand.get_localized_name(self.context.get("language")) if obj.brand else None

    def get_primary_media(self, obj):
        media = list(obj.media.all())
        if not media:
            return None
        return PublicProductMediaSerializer(media[0], context=self.context).data

    def get_variant_count(self, obj):
        return len(list(obj.variants.all()))

    def get_active_offer_count(self, obj):
        return sum(len(getattr(v, "active_offers", [])) for v in obj.variants.all())


class PublicProductDetailSerializer(PublicProductListSerializer):
    """Customer-facing detail serializer with full specs, variants, offers, and media."""

    description = serializers.SerializerMethodField()
    variants = PublicProductVariantSerializer(many=True, read_only=True)
    offers = serializers.SerializerMethodField()
    media = PublicProductMediaSerializer(many=True, read_only=True)

    class Meta(PublicProductListSerializer.Meta):
        fields = (
            *PublicProductListSerializer.Meta.fields,
            "description",
            "specifications",
            "gtin",
            "mpn",
            "variants",
            "offers",
            "media",
        )
        read_only_fields = fields

    def get_description(self, obj):
        return obj.get_localized_description(self.context.get("language"))

    def get_offers(self, obj):
        collected = []
        for variant in obj.variants.all():
            collected.extend(getattr(variant, "active_offers", []))
        collected.sort(key=lambda item: (item.price, item.id))
        return PublicOfferSerializer(collected, many=True, context=self.context).data


class ProductVariantManageSerializer(serializers.ModelSerializer):
    """Admin/vendor-proposal variant read serializer."""

    class Meta:
        model = ProductVariant
        fields = (
            "public_id",
            "sku_code",
            "title_suffix",
            "variant_attributes",
            "attribute_signature",
            "gtin",
            "mpn",
            "is_default",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ProductVariantWriteSerializer(serializers.Serializer):
    """Input validation for creating/updating a ProductVariant."""

    sku_code = serializers.SlugField(max_length=120, required=False, allow_blank=True)
    title_suffix = serializers.JSONField(required=False)
    variant_attributes = serializers.JSONField(required=False)
    gtin = serializers.CharField(max_length=32, required=False, allow_blank=True)
    mpn = serializers.CharField(max_length=64, required=False, allow_blank=True)
    is_default = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)


class ProductMediaManageSerializer(serializers.ModelSerializer):
    """Admin/vendor-proposal media read serializer."""

    variant_public_id = serializers.UUIDField(
        source="variant.public_id", read_only=True, allow_null=True
    )
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductMedia
        fields = (
            "public_id",
            "variant_public_id",
            "image_url",
            "alt_text",
            "display_order",
            "is_primary",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_image_url(self, obj):
        return obj.image.url if obj.image else None


class ProductMediaUploadSerializer(serializers.Serializer):
    """Multipart upload validation for ProductMedia."""

    image = serializers.ImageField()
    variant_public_id = serializers.UUIDField(required=False, allow_null=True)
    alt_text = serializers.JSONField(required=False)
    display_order = serializers.IntegerField(min_value=0, required=False, default=0)
    is_primary = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)

    def validate_variant_public_id(self, value):
        if value is None:
            return None
        variant = ProductVariant.objects.filter(public_id=value).first()
        if variant is None:
            raise serializers.ValidationError("Product variant not found.")
        return variant


class ProductMediaUpdateSerializer(serializers.Serializer):
    """Partial update validation for ProductMedia metadata."""

    alt_text = serializers.JSONField(required=False)
    display_order = serializers.IntegerField(min_value=0, required=False)
    is_primary = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)


class CatalogModerationLogSerializer(serializers.ModelSerializer):
    """Append-only moderation history serializer."""

    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = CatalogModerationLog
        fields = (
            "public_id",
            "from_status",
            "to_status",
            "action",
            "reason",
            "metadata",
            "actor_email",
            "created_at",
        )
        read_only_fields = fields


class AdminProductReadSerializer(serializers.ModelSerializer):
    """Full administrative serializer for canonical products and proposals."""

    category_public_id = serializers.UUIDField(source="category.public_id", read_only=True)
    category_slug = serializers.SlugField(source="category.slug", read_only=True)
    brand_public_id = serializers.UUIDField(
        source="brand.public_id", read_only=True, allow_null=True
    )
    brand_slug = serializers.SlugField(source="brand.slug", read_only=True, allow_null=True)
    proposed_by_vendor_public_id = serializers.UUIDField(
        source="proposed_by_vendor.public_id", read_only=True, allow_null=True
    )
    merged_into_public_id = serializers.UUIDField(
        source="merged_into.public_id", read_only=True, allow_null=True
    )
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email", read_only=True, allow_null=True
    )
    variants = ProductVariantManageSerializer(many=True, read_only=True)
    media = ProductMediaManageSerializer(many=True, read_only=True)
    moderation_logs = CatalogModerationLogSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = (
            "public_id",
            "slug",
            "title",
            "short_description",
            "description",
            "specifications",
            "gtin",
            "mpn",
            "category_public_id",
            "category_slug",
            "brand_public_id",
            "brand_slug",
            "proposed_by_vendor_public_id",
            "merged_into_public_id",
            "moderation_status",
            "is_active",
            "reviewed_by_email",
            "reviewed_at",
            "published_at",
            "rejection_reason",
            "moderation_notes",
            "variants",
            "media",
            "moderation_logs",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class VendorProposalReadSerializer(AdminProductReadSerializer):
    """Vendor-facing proposal representation omitting internal admin moderation_notes."""

    class Meta(AdminProductReadSerializer.Meta):
        fields = tuple(f for f in AdminProductReadSerializer.Meta.fields if f != "moderation_notes")
        read_only_fields = fields


class ProductWriteSerializer(serializers.Serializer):
    """Input validation for creating/updating canonical products and vendor proposals."""

    category_public_id = serializers.UUIDField(required=False)
    brand_public_id = serializers.UUIDField(required=False, allow_null=True)
    slug = serializers.SlugField(max_length=200, required=False)
    title = serializers.JSONField(required=False)
    short_description = serializers.JSONField(required=False)
    description = serializers.JSONField(required=False)
    specifications = serializers.JSONField(required=False)
    gtin = serializers.CharField(max_length=32, required=False, allow_blank=True)
    mpn = serializers.CharField(max_length=64, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    publish = serializers.BooleanField(required=False, default=False)
    default_variant_attributes = serializers.JSONField(required=False)

    def validate_title(self, value):
        return _require_non_empty_locale_map(value, "title")

    def validate_category_public_id(self, value):
        category = Category.objects.filter(public_id=value).first()
        if category is None:
            raise serializers.ValidationError("Category not found.")
        return category

    def validate_brand_public_id(self, value):
        if value is None:
            return None
        brand = Brand.objects.filter(public_id=value).first()
        if brand is None:
            raise serializers.ValidationError("Brand not found.")
        return brand


class ProductModerateSerializer(serializers.Serializer):
    """Input validation for platform-admin moderation transitions."""

    action = serializers.ChoiceField(
        choices=("approve", "request_changes", "reject", "suspend", "merge")
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    target_product_public_id = serializers.UUIDField(required=False, allow_null=True)
