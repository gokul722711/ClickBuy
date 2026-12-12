"""Catalogue taxonomy, attribute schema, and attribute payload validation services."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from common.audit import record_audit_log

from .models import (
    OPTION_BASED_DATA_TYPES,
    AttributeDataType,
    AttributeOption,
    Brand,
    Category,
    CategoryAttribute,
)
from .selectors import get_effective_category_attributes


class CatalogServiceError(Exception):
    """Domain error raised by catalog services."""

    def __init__(self, message, code="catalog_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details if details is not None else ({field: [message]} if field else {})


def _compute_path_and_depth(slug, parent):
    if parent is None:
        return slug, 0
    return f"{parent.path}/{slug}", parent.depth + 1


def create_category(*, actor, data, request=None):
    """Create a category computing materialized path and depth atomically."""
    parent = data.get("parent")
    slug = data["slug"]
    if Category.objects.filter(slug=slug).exists():
        raise CatalogServiceError(
            f"Category slug '{slug}' already exists.",
            code="category_slug_exists",
            status_code=400,
            field="slug",
        )

    path, depth = _compute_path_and_depth(slug, parent)
    try:
        with transaction.atomic():
            category = Category.objects.create(
                parent=parent,
                slug=slug,
                path=path,
                depth=depth,
                name=data["name"],
                description=data.get("description", {}),
                allows_products=data.get("allows_products", True),
                is_active=data.get("is_active", True),
                display_order=data.get("display_order", 0),
            )
            record_audit_log(
                actor=actor,
                action="catalog.category_created",
                target_type="category",
                target_id=category.public_id,
                changes={"slug": category.slug, "path": category.path},
                request=request,
            )
    except IntegrityError as exc:
        raise CatalogServiceError(
            "Category conflicts with an existing slug or path.",
            code="category_conflict",
            status_code=400,
        ) from exc

    return category


def update_category(*, actor, category_uuid, data, request=None):
    """Update a category and cascade path/depth updates to descendants when moved/renamed."""
    with transaction.atomic():
        category = Category.objects.select_for_update().filter(public_id=category_uuid).first()
        if category is None:
            raise CatalogServiceError(
                "Category not found.", code="category_not_found", status_code=404
            )

        old_path = category.path
        old_depth = category.depth
        new_slug = data.get("slug", category.slug)
        new_parent = data["parent"] if "parent" in data else category.parent

        if new_parent is not None:
            if new_parent.id == category.id or new_parent.path.startswith(f"{old_path}/"):
                raise CatalogServiceError(
                    "Cannot move a category beneath itself or one of its descendants.",
                    code="category_cycle_invalid",
                    status_code=400,
                    field="parent_public_id",
                )

        if new_slug != category.slug and Category.objects.filter(slug=new_slug).exclude(
            pk=category.pk
        ).exists():
            raise CatalogServiceError(
                f"Category slug '{new_slug}' already exists.",
                code="category_slug_exists",
                status_code=400,
                field="slug",
            )

        new_path, new_depth = _compute_path_and_depth(new_slug, new_parent)
        depth_delta = new_depth - old_depth

        category.slug = new_slug
        category.parent = new_parent
        category.path = new_path
        category.depth = new_depth
        for field in ("name", "description", "allows_products", "is_active", "display_order"):
            if field in data:
                setattr(category, field, data[field])
        category.save()

        if new_path != old_path or depth_delta != 0:
            descendants = list(
                Category.objects.select_for_update().filter(path__startswith=f"{old_path}/")
            )
            for child in descendants:
                suffix = child.path[len(old_path) :]
                child.path = f"{new_path}{suffix}"
                child.depth = max(0, child.depth + depth_delta)
                child.save(update_fields=["path", "depth", "updated_at"])

        record_audit_log(
            actor=actor,
            action="catalog.category_updated",
            target_type="category",
            target_id=category.public_id,
            changes={"slug": category.slug, "path": category.path},
            request=request,
        )
    return category


def delete_category(*, actor, category_uuid, request=None):
    """Delete a category only when it has no child categories or protected references."""
    with transaction.atomic():
        category = Category.objects.select_for_update().filter(public_id=category_uuid).first()
        if category is None:
            raise CatalogServiceError(
                "Category not found.", code="category_not_found", status_code=404
            )

        target_id = str(category.public_id)
        slug = category.slug
        try:
            category.delete()
        except ProtectedError as exc:
            raise CatalogServiceError(
                "Category cannot be deleted while it has child categories or linked records.",
                code="category_in_use",
                status_code=409,
            ) from exc

        record_audit_log(
            actor=actor,
            action="catalog.category_deleted",
            target_type="category",
            target_id=target_id,
            changes={"slug": slug},
            request=request,
        )


def create_brand(*, actor, data, request=None):
    """Create a canonical brand."""
    if Brand.objects.filter(slug=data["slug"]).exists():
        raise CatalogServiceError(
            f"Brand slug '{data['slug']}' already exists.",
            code="brand_slug_exists",
            status_code=400,
            field="slug",
        )
    with transaction.atomic():
        brand = Brand.objects.create(
            slug=data["slug"],
            name=data["name"],
            description=data.get("description", {}),
            is_active=data.get("is_active", True),
        )
        record_audit_log(
            actor=actor,
            action="catalog.brand_created",
            target_type="brand",
            target_id=brand.public_id,
            changes={"slug": brand.slug},
            request=request,
        )
    return brand


def update_brand(*, actor, brand_uuid, data, request=None):
    """Update a canonical brand."""
    with transaction.atomic():
        brand = Brand.objects.select_for_update().filter(public_id=brand_uuid).first()
        if brand is None:
            raise CatalogServiceError("Brand not found.", code="brand_not_found", status_code=404)

        if "slug" in data and Brand.objects.filter(slug=data["slug"]).exclude(pk=brand.pk).exists():
            raise CatalogServiceError(
                f"Brand slug '{data['slug']}' already exists.",
                code="brand_slug_exists",
                status_code=400,
                field="slug",
            )
        updated = []
        for field in ("slug", "name", "description", "is_active"):
            if field in data:
                setattr(brand, field, data[field])
                updated.append(field)
        if updated:
            brand.save(update_fields=[*updated, "updated_at"])
        record_audit_log(
            actor=actor,
            action="catalog.brand_updated",
            target_type="brand",
            target_id=brand.public_id,
            changes={"updated": updated},
            request=request,
        )
    return brand


def delete_brand(*, actor, brand_uuid, request=None):
    """Delete an unreferenced brand."""
    with transaction.atomic():
        brand = Brand.objects.select_for_update().filter(public_id=brand_uuid).first()
        if brand is None:
            raise CatalogServiceError("Brand not found.", code="brand_not_found", status_code=404)
        target_id = str(brand.public_id)
        slug = brand.slug
        try:
            brand.delete()
        except ProtectedError as exc:
            raise CatalogServiceError(
                "Brand cannot be deleted while referenced by products.",
                code="brand_in_use",
                status_code=409,
            ) from exc
        record_audit_log(
            actor=actor,
            action="catalog.brand_deleted",
            target_type="brand",
            target_id=target_id,
            changes={"slug": slug},
            request=request,
        )


def _validate_rules_schema(validation_rules):
    if not isinstance(validation_rules, dict):
        raise CatalogServiceError(
            "validation_rules must be a JSON object.",
            code="invalid_validation_rules",
            status_code=400,
            field="validation_rules",
        )
    if "regex" in validation_rules:
        try:
            re.compile(str(validation_rules["regex"]))
        except re.error as exc:
            raise CatalogServiceError(
                f"Invalid regex in validation_rules: {exc}",
                code="invalid_validation_rules",
                status_code=400,
                field="validation_rules",
            ) from exc


def create_category_attribute(*, actor, category, data, request=None):
    """Create a dynamic CategoryAttribute on a category."""
    if CategoryAttribute.objects.filter(category=category, code=data["code"]).exists():
        raise CatalogServiceError(
            f"Attribute code '{data['code']}' already exists on category '{category.slug}'.",
            code="attribute_code_exists",
            status_code=400,
            field="code",
        )
    validation_rules = data.get("validation_rules", {})
    _validate_rules_schema(validation_rules)

    with transaction.atomic():
        attribute = CategoryAttribute.objects.create(
            category=category,
            code=data["code"],
            labels=data["labels"],
            data_type=data["data_type"],
            unit=data.get("unit", ""),
            validation_rules=validation_rules,
            is_required=data.get("is_required", False),
            is_searchable=data.get("is_searchable", False),
            is_filterable=data.get("is_filterable", False),
            is_displayable=data.get("is_displayable", True),
            is_variant_axis=data.get("is_variant_axis", False),
            inherit_to_children=data.get("inherit_to_children", True),
            display_order=data.get("display_order", 0),
            is_active=data.get("is_active", True),
        )
        record_audit_log(
            actor=actor,
            action="catalog.attribute_created",
            target_type="category_attribute",
            target_id=attribute.public_id,
            changes={"category": category.slug, "code": attribute.code},
            request=request,
        )
    return attribute


def update_category_attribute(*, actor, attribute_uuid, data, request=None):
    """Update a CategoryAttribute definition safely."""
    with transaction.atomic():
        attribute = CategoryAttribute.objects.select_for_update().filter(
            public_id=attribute_uuid
        ).first()
        if attribute is None:
            raise CatalogServiceError(
                "Category attribute not found.",
                code="attribute_not_found",
                status_code=404,
            )

        if "validation_rules" in data:
            _validate_rules_schema(data["validation_rules"])

        new_type = data.get("data_type", attribute.data_type)
        if new_type not in OPTION_BASED_DATA_TYPES and attribute.options.exists():
            raise CatalogServiceError(
                "Cannot change to a non-option data_type while options exist.",
                code="attribute_has_options",
                status_code=400,
                field="data_type",
            )

        mutable = (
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
        )
        updated = []
        for field in mutable:
            if field in data:
                setattr(attribute, field, data[field])
                updated.append(field)
        if updated:
            attribute.save(update_fields=[*updated, "updated_at"])
        record_audit_log(
            actor=actor,
            action="catalog.attribute_updated",
            target_type="category_attribute",
            target_id=attribute.public_id,
            changes={"updated": updated},
            request=request,
        )
    return CategoryAttribute.objects.prefetch_related("options").get(pk=attribute.pk)


def delete_category_attribute(*, actor, attribute_uuid, request=None):
    """Delete a CategoryAttribute."""
    with transaction.atomic():
        attribute = CategoryAttribute.objects.select_for_update().filter(
            public_id=attribute_uuid
        ).first()
        if attribute is None:
            raise CatalogServiceError(
                "Category attribute not found.",
                code="attribute_not_found",
                status_code=404,
            )
        target_id = str(attribute.public_id)
        code = attribute.code
        attribute.delete()
        record_audit_log(
            actor=actor,
            action="catalog.attribute_deleted",
            target_type="category_attribute",
            target_id=target_id,
            changes={"code": code},
            request=request,
        )


def create_attribute_option(*, actor, attribute_uuid, data, request=None):
    """Add an allowed AttributeOption to a select/multi_select CategoryAttribute."""
    attribute = CategoryAttribute.objects.filter(public_id=attribute_uuid).first()
    if attribute is None:
        raise CatalogServiceError(
            "Category attribute not found.", code="attribute_not_found", status_code=404
        )
    if attribute.data_type not in OPTION_BASED_DATA_TYPES:
        raise CatalogServiceError(
            "Options can only be added to select or multi_select attributes.",
            code="attribute_not_option_based",
            status_code=400,
        )
    if AttributeOption.objects.filter(attribute=attribute, value=data["value"]).exists():
        raise CatalogServiceError(
            f"Option value '{data['value']}' already exists.",
            code="option_value_exists",
            status_code=400,
            field="value",
        )
    with transaction.atomic():
        option = AttributeOption.objects.create(
            attribute=attribute,
            value=data["value"],
            labels=data["labels"],
            metadata=data.get("metadata", {}),
            display_order=data.get("display_order", 0),
            is_active=data.get("is_active", True),
        )
        record_audit_log(
            actor=actor,
            action="catalog.attribute_option_created",
            target_type="attribute_option",
            target_id=option.public_id,
            changes={"attribute": attribute.code, "value": option.value},
            request=request,
        )
    return option


def update_attribute_option(*, actor, attribute_uuid, option_uuid, data, request=None):
    """Update an AttributeOption."""
    with transaction.atomic():
        option = (
            AttributeOption.objects.select_for_update(of=("self",))
            .select_related("attribute")
            .filter(attribute__public_id=attribute_uuid, public_id=option_uuid)
            .first()
        )
        if option is None:
            raise CatalogServiceError(
                "Attribute option not found.", code="option_not_found", status_code=404
            )

        if "value" in data and AttributeOption.objects.filter(
            attribute=option.attribute, value=data["value"]
        ).exclude(pk=option.pk).exists():
            raise CatalogServiceError(
                f"Option value '{data['value']}' already exists.",
                code="option_value_exists",
                status_code=400,
                field="value",
            )
        updated = []
        for field in ("value", "labels", "metadata", "display_order", "is_active"):
            if field in data:
                setattr(option, field, data[field])
                updated.append(field)
        if updated:
            option.save(update_fields=[*updated, "updated_at"])
        record_audit_log(
            actor=actor,
            action="catalog.attribute_option_updated",
            target_type="attribute_option",
            target_id=option.public_id,
            changes={"updated": updated},
            request=request,
        )
    return option


def delete_attribute_option(*, actor, attribute_uuid, option_uuid, request=None):
    """Delete an AttributeOption."""
    with transaction.atomic():
        option = (
            AttributeOption.objects.select_for_update()
            .filter(attribute__public_id=attribute_uuid, public_id=option_uuid)
            .first()
        )
        if option is None:
            raise CatalogServiceError(
                "Attribute option not found.", code="option_not_found", status_code=404
            )
        target_id = str(option.public_id)
        val = option.value
        option.delete()
        record_audit_log(
            actor=actor,
            action="catalog.attribute_option_deleted",
            target_type="attribute_option",
            target_id=target_id,
            changes={"value": val},
            request=request,
        )


def _validate_single_value(attr, raw_val, allowed_values):
    rules = attr.validation_rules or {}
    dtype = attr.data_type

    if dtype == AttributeDataType.TEXT:
        if not isinstance(raw_val, str) or not raw_val.strip():
            return "Expected a non-empty text value."
        if "max_length" in rules and len(raw_val) > int(rules["max_length"]):
            return f"Must be at most {rules['max_length']} characters."
        if "regex" in rules and not re.fullmatch(str(rules["regex"]), raw_val):
            return "Value does not match required format."
        return None

    if dtype == AttributeDataType.INTEGER:
        if isinstance(raw_val, bool) or not isinstance(raw_val, int):
            return "Expected an integer value."
        if "min" in rules and raw_val < int(rules["min"]):
            return f"Must be >= {rules['min']}."
        if "max" in rules and raw_val > int(rules["max"]):
            return f"Must be <= {rules['max']}."
        return None

    if dtype == AttributeDataType.DECIMAL:
        if isinstance(raw_val, bool):
            return "Expected a decimal number."
        try:
            num = Decimal(str(raw_val))
        except (InvalidOperation, ValueError):
            return "Expected a decimal number."
        if "min" in rules and num < Decimal(str(rules["min"])):
            return f"Must be >= {rules['min']}."
        if "max" in rules and num > Decimal(str(rules["max"])):
            return f"Must be <= {rules['max']}."
        return None

    if dtype == AttributeDataType.BOOLEAN:
        if not isinstance(raw_val, bool):
            return "Expected a boolean value."
        return None

    if dtype == AttributeDataType.DATE:
        if not isinstance(raw_val, str):
            return "Expected an ISO date string (YYYY-MM-DD)."
        try:
            parsed_date = date.fromisoformat(raw_val)
        except ValueError:
            return "Expected a valid ISO date string (YYYY-MM-DD)."
        if "min" in rules:
            try:
                if parsed_date < date.fromisoformat(str(rules["min"])):
                    return f"Must be on or after {rules['min']}."
            except ValueError:
                pass
        if "max" in rules:
            try:
                if parsed_date > date.fromisoformat(str(rules["max"])):
                    return f"Must be on or before {rules['max']}."
            except ValueError:
                pass
        return None

    if dtype == AttributeDataType.SELECT:
        if not isinstance(raw_val, str) or raw_val not in allowed_values:
            return f"Must be one of: {', '.join(sorted(allowed_values))}."
        return None

    if dtype == AttributeDataType.MULTI_SELECT:
        if not isinstance(raw_val, list) or not raw_val:
            return "Expected a non-empty list of allowed option values."
        invalid = [v for v in raw_val if not isinstance(v, str) or v not in allowed_values]
        if invalid:
            return f"Invalid option(s): {', '.join(map(str, invalid))}."
        return None

    return None


def validate_category_attribute_values(
    category,
    specifications,
    variant_attributes=None,
    *,
    check_required_specs=True,
    check_required_variants=False,
):
    """
    Validate specification & variant-axis JSON payloads against inherited category attributes.

    Raises CatalogServiceError with structured field details if invalid.
    """
    specs = specifications or {}
    variants = variant_attributes or {}
    if not isinstance(specs, dict) or not isinstance(variants, dict):
        raise CatalogServiceError(
            "Attributes must be JSON objects.",
            code="invalid_attribute_payload",
            status_code=400,
        )

    effective = get_effective_category_attributes(category, active_only=True)
    spec_schema = {}
    variant_schema = {}
    allowed_map = {}

    for entry in effective:
        attr = entry["attribute"]
        allowed_map[attr.code] = {opt.value for opt in entry["resolved_options"]}
        if attr.is_variant_axis:
            variant_schema[attr.code] = attr
        else:
            spec_schema[attr.code] = attr

    errors = {}
    for code in specs:
        if code not in spec_schema:
            msg = (
                "Variant-axis attributes belong in variant_attributes, not specifications."
                if code in variant_schema
                else "Unknown or inactive specification attribute for this category."
            )
            errors[code] = [msg]
        else:
            err = _validate_single_value(spec_schema[code], specs[code], allowed_map[code])
            if err:
                errors[code] = [err]

    if check_required_specs:
        for code, attr in spec_schema.items():
            if attr.is_required and code not in specs:
                errors[code] = ["This specification attribute is required for this category."]

    for code in variants:
        if code not in variant_schema:
            msg = (
                "Specification attributes belong in specifications, not variant_attributes."
                if code in spec_schema
                else "Unknown or inactive variant attribute for this category."
            )
            errors[code] = [msg]
        else:
            err = _validate_single_value(
                variant_schema[code], variants[code], allowed_map[code]
            )
            if err:
                errors[code] = [err]

    if check_required_variants or variant_attributes is not None:
        for code, attr in variant_schema.items():
            if attr.is_required and code not in variants:
                errors[code] = ["This variant attribute is required for this category."]

    if errors:
        raise CatalogServiceError(
            "Category attribute validation failed.",
            code="attribute_validation_failed",
            status_code=400,
            details=errors,
        )
