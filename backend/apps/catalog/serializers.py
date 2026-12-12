"""Serializers for public category/brand/attribute discovery and admin taxonomy management."""

from rest_framework import serializers

from .models import AttributeDataType, AttributeOption, Brand, Category, CategoryAttribute


def _require_non_empty_locale_map(value, field_name):
    if not isinstance(value, dict) or not value:
        raise serializers.ValidationError(f"{field_name} must be a non-empty locale map object.")
    has_text = any(isinstance(v, str) and v.strip() for v in value.values())
    if not has_text:
        raise serializers.ValidationError(
            f"{field_name} must contain at least one non-empty string."
        )
    return value


class BrandPublicSerializer(serializers.ModelSerializer):
    """Localized customer-facing brand serializer."""

    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()

    class Meta:
        model = Brand
        fields = ("public_id", "slug", "name", "description")
        read_only_fields = fields

    def get_name(self, obj):
        return obj.get_localized_name(self.context.get("language"))

    def get_description(self, obj):
        return obj.get_localized_description(self.context.get("language"))


class AdminBrandSerializer(serializers.ModelSerializer):
    """Administrator read/write serializer preserving raw JSONB locale maps."""

    class Meta:
        model = Brand
        fields = (
            "public_id",
            "slug",
            "name",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("public_id", "created_at", "updated_at")

    def validate_name(self, value):
        return _require_non_empty_locale_map(value, "name")


class AdminCategoryReadSerializer(serializers.ModelSerializer):
    """Administrator read serializer for Category."""

    parent_public_id = serializers.UUIDField(
        source="parent.public_id", read_only=True, allow_null=True
    )

    class Meta:
        model = Category
        fields = (
            "public_id",
            "parent_public_id",
            "slug",
            "path",
            "depth",
            "name",
            "description",
            "allows_products",
            "is_active",
            "display_order",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AdminCategoryWriteSerializer(serializers.Serializer):
    """Input validation for creating and updating categories."""

    parent_public_id = serializers.UUIDField(required=False, allow_null=True)
    slug = serializers.SlugField(max_length=160, required=False)
    name = serializers.JSONField(required=False)
    description = serializers.JSONField(required=False)
    allows_products = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)
    display_order = serializers.IntegerField(min_value=0, required=False)

    def validate_name(self, value):
        return _require_non_empty_locale_map(value, "name")

    def validate_parent_public_id(self, value):
        if value is None:
            return None
        parent = Category.objects.filter(public_id=value).first()
        if parent is None:
            raise serializers.ValidationError("Parent category not found.")
        return parent


class AdminAttributeOptionSerializer(serializers.ModelSerializer):
    """Administrator read/write serializer for AttributeOption."""

    class Meta:
        model = AttributeOption
        fields = (
            "public_id",
            "value",
            "labels",
            "metadata",
            "display_order",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("public_id", "created_at", "updated_at")

    def validate_labels(self, value):
        return _require_non_empty_locale_map(value, "labels")


class AdminCategoryAttributeReadSerializer(serializers.ModelSerializer):
    """Administrator read serializer for CategoryAttribute with nested options."""

    category_public_id = serializers.UUIDField(source="category.public_id", read_only=True)
    category_slug = serializers.SlugField(source="category.slug", read_only=True)
    options = AdminAttributeOptionSerializer(many=True, read_only=True)

    class Meta:
        model = CategoryAttribute
        fields = (
            "public_id",
            "category_public_id",
            "category_slug",
            "code",
            "labels",
            "data_type",
            "unit",
            "validation_rules",
            "is_required",
            "is_searchable",
            "is_filterable",
            "is_displayable",
            "is_variant_axis",
            "inherit_to_children",
            "display_order",
            "is_active",
            "options",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AdminCategoryAttributeWriteSerializer(serializers.Serializer):
    """Input validation for creating and updating CategoryAttribute."""

    category_public_id = serializers.UUIDField(required=False)
    code = serializers.SlugField(max_length=80, required=False)
    labels = serializers.JSONField(required=False)
    data_type = serializers.ChoiceField(choices=AttributeDataType.choices, required=False)
    unit = serializers.CharField(max_length=32, required=False, allow_blank=True)
    validation_rules = serializers.JSONField(required=False)
    is_required = serializers.BooleanField(required=False)
    is_searchable = serializers.BooleanField(required=False)
    is_filterable = serializers.BooleanField(required=False)
    is_displayable = serializers.BooleanField(required=False)
    is_variant_axis = serializers.BooleanField(required=False)
    inherit_to_children = serializers.BooleanField(required=False)
    display_order = serializers.IntegerField(min_value=0, required=False)
    is_active = serializers.BooleanField(required=False)

    def validate_labels(self, value):
        return _require_non_empty_locale_map(value, "labels")

    def validate_category_public_id(self, value):
        category = Category.objects.filter(public_id=value).first()
        if category is None:
            raise serializers.ValidationError("Category not found.")
        return category


def serialize_effective_attribute(entry, language=None):
    """Serialize a resolved CategoryAttribute + inherited flag + localized options."""
    attr = entry["attribute"]
    return {
        "public_id": str(attr.public_id),
        "code": attr.code,
        "label": attr.get_localized_label(language),
        "data_type": attr.data_type,
        "unit": attr.unit,
        "validation_rules": attr.validation_rules,
        "is_required": attr.is_required,
        "is_searchable": attr.is_searchable,
        "is_filterable": attr.is_filterable,
        "is_displayable": attr.is_displayable,
        "is_variant_axis": attr.is_variant_axis,
        "is_active": attr.is_active,
        "display_order": attr.display_order,
        "inherited_from": entry["inherited_from_slug"],
        "options": [
            {
                "public_id": str(opt.public_id),
                "value": opt.value,
                "label": opt.get_localized_label(language),
                "metadata": opt.metadata,
                "display_order": opt.display_order,
            }
            for opt in entry["resolved_options"]
        ],
    }
