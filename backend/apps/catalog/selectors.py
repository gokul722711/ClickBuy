"""Read-only selectors for category hierarchy, brand listing, and attribute inheritance."""

from decimal import Decimal, InvalidOperation

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import Exists, F, Max, Min, OuterRef, Prefetch, Q

from apps.vendors.models import VendorStatus

from .models import (
    Brand,
    Category,
    CategoryAttribute,
    Inventory,
    ModerationStatus,
    OfferModerationStatus,
    OfferStatus,
    Product,
    ProductMedia,
    ProductVariant,
    StockMovement,
    VendorOffer,
)


def list_categories(*, active_only=True):
    """Fetch categories ordered cleanly for flat or tree serialization."""
    qs = Category.objects.select_related("parent").all()
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("depth", "display_order", "slug")


def get_category_by_slug(slug, *, active_only=True):
    """Retrieve a single category by slug."""
    qs = Category.objects.select_related("parent").filter(slug=slug)
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.first()


def get_category_by_uuid(category_uuid):
    """Retrieve a category by public UUID for administrative management."""
    return Category.objects.select_related("parent").filter(public_id=category_uuid).first()


def get_category_ancestors(category, *, active_only=True):
    """
    Return ancestor chain ordered [root, ..., parent, category] in a single query.

    Uses the materialized slug path so arbitrary depth requires no recursive SQL CTEs.
    """
    segments = [part for part in (category.path or "").split("/") if part]
    ancestor_paths = ["/".join(segments[: i + 1]) for i in range(len(segments))]
    qs = Category.objects.filter(path__in=ancestor_paths)
    if active_only:
        qs = qs.filter(is_active=True)
    return list(qs.order_by("depth", "slug"))


def build_category_tree(categories, language=None):
    """Construct nested category tree dicts in O(n) from flat ordered categories."""
    nodes_by_id = {}
    roots = []

    for cat in categories:
        nodes_by_id[cat.id] = {
            "public_id": str(cat.public_id),
            "slug": cat.slug,
            "path": cat.path,
            "depth": cat.depth,
            "name": cat.get_localized_name(language),
            "description": cat.get_localized_description(language),
            "allows_products": cat.allows_products,
            "display_order": cat.display_order,
            "children": [],
        }

    for cat in categories:
        node = nodes_by_id[cat.id]
        if cat.parent_id and cat.parent_id in nodes_by_id:
            nodes_by_id[cat.parent_id]["children"].append(node)
        else:
            roots.append(node)

    return roots


def get_effective_category_attributes(category, *, active_only=True):
    """
    Resolve effective attributes for `category` by walking ancestors -> category.

    - Ancestor attributes require `inherit_to_children=True` to propagate down.
    - Direct attributes on `category` always apply and override matching `code` entries
      inherited from ancestors (retaining inherited options if the override has none).
    """
    ancestors = get_category_ancestors(category, active_only=active_only)
    if not ancestors or ancestors[-1].id != category.id:
        ancestors = [*ancestors, category]

    ancestor_ids = [cat.id for cat in ancestors]
    attrs_qs = CategoryAttribute.objects.prefetch_related("options").filter(
        category_id__in=ancestor_ids
    )
    if active_only:
        attrs_qs = attrs_qs.filter(is_active=True)

    attrs_by_cat = {}
    for attr in attrs_qs.order_by("display_order", "code"):
        attrs_by_cat.setdefault(attr.category_id, []).append(attr)

    resolved_by_code = {}
    for cat in ancestors:
        is_target = cat.id == category.id
        for attr in attrs_by_cat.get(cat.id, []):
            if not is_target and not attr.inherit_to_children:
                continue

            options_list = [
                opt
                for opt in attr.options.all()
                if (not active_only or opt.is_active)
            ]
            existing = resolved_by_code.get(attr.code)
            if existing is not None and not options_list:
                options_list = existing["resolved_options"]

            resolved_by_code[attr.code] = {
                "attribute": attr,
                "inherited_from_slug": None if is_target else cat.slug,
                "resolved_options": options_list,
            }

    return sorted(
        resolved_by_code.values(),
        key=lambda item: (item["attribute"].display_order, item["attribute"].code),
    )


def list_brands(*, active_only=True):
    """List brands ordered by slug."""
    qs = Brand.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("slug")


def get_brand_by_uuid(brand_uuid):
    """Retrieve a brand by public UUID."""
    return Brand.objects.filter(public_id=brand_uuid).first()


def list_admin_attributes(*, category_uuid=None):
    """List category attributes for platform admins, optionally filtered by category."""
    qs = CategoryAttribute.objects.select_related("category").prefetch_related("options").all()
    if category_uuid:
        qs = qs.filter(category__public_id=category_uuid)
    return qs.order_by("category__depth", "category__slug", "display_order", "code")


def get_attribute_by_uuid(attribute_uuid):
    """Retrieve one CategoryAttribute with prefetched options."""
    return (
        CategoryAttribute.objects.select_related("category")
        .prefetch_related("options")
        .filter(public_id=attribute_uuid)
        .first()
    )


def _product_detail_queryset():
    return Product.objects.select_related(
        "category", "brand", "proposed_by_vendor", "merged_into", "reviewed_by"
    ).prefetch_related(
        Prefetch("variants", queryset=ProductVariant.objects.order_by("-is_default", "id")),
        Prefetch(
            "media",
            queryset=ProductMedia.objects.order_by("-is_primary", "display_order", "id"),
        ),
        "moderation_logs__actor",
    )


ELIGIBLE_OFFER_Q = Q(
    status=OfferStatus.ACTIVE,
    moderation_status=OfferModerationStatus.APPROVED,
    vendor__status=VendorStatus.APPROVED,
)

ELIGIBLE_VARIANT_OFFER_Q = Q(
    variants__is_active=True,
    variants__offers__status=OfferStatus.ACTIVE,
    variants__offers__moderation_status=OfferModerationStatus.APPROVED,
    variants__offers__vendor__status=VendorStatus.APPROVED,
)


def _coerce_attr_filter_value(raw_str, data_type=None):
    """Coerce query-string attribute value cleanly for PostgreSQL JSONB containment."""
    val = raw_str.strip()
    if data_type == "boolean" or val.lower() in {"true", "false"}:
        if val.lower() in {"true", "1"}:
            return True
        if val.lower() in {"false", "0"}:
            return False
    if data_type == "integer":
        try:
            return int(val)
        except ValueError:
            return val
    if data_type == "decimal":
        try:
            return float(Decimal(val))
        except (InvalidOperation, ValueError):
            return val
    if data_type == "multi_select":
        return [val]
    return val


def _apply_attribute_filters(qs, attr_filters, attr_type_map):
    for code, raw_val in (attr_filters or {}).items():
        if not raw_val:
            continue
        dtype = attr_type_map.get(code)
        parts = [p.strip() for p in str(raw_val).split(",") if p.strip()]
        if not parts:
            continue

        value_q = Q()
        for part in parts:
            coerced = _coerce_attr_filter_value(part, dtype)
            if dtype == "multi_select":
                value_q |= Q(specifications__contains={code: coerced}) | Q(
                    variants__is_active=True,
                    variants__variant_attributes__contains={code: coerced},
                )
            else:
                # For untyped string fallback on integers/decimals when category isn't pinned
                alts = [coerced]
                if dtype is None and isinstance(coerced, str):
                    if coerced.isdigit():
                        alts.append(int(coerced))
                    else:
                        try:
                            alts.append(float(Decimal(coerced)))
                        except (InvalidOperation, ValueError):
                            pass
                for candidate in alts:
                    value_q |= Q(specifications__contains={code: candidate}) | Q(
                        variants__is_active=True,
                        variants__variant_attributes__contains={code: candidate},
                    )
                    # Support multi_select array containment even without category context
                    value_q |= Q(specifications__contains={code: [candidate]}) | Q(
                        variants__is_active=True,
                        variants__variant_attributes__contains={code: [candidate]},
                    )
        qs = qs.filter(value_q)
    return qs


def list_public_products(
    *,
    category_slug=None,
    brand_slug=None,
    query=None,
    min_price=None,
    max_price=None,
    in_stock=False,
    attr_filters=None,
    sort=None,
):
    """List published canonical products with search, category, dynamic attr & price filters."""
    qs = (
        Product.objects.select_related("category", "brand")
        .prefetch_related(
            Prefetch(
                "variants",
                queryset=ProductVariant.objects.filter(is_active=True)
                .prefetch_related(
                    Prefetch(
                        "offers",
                        queryset=VendorOffer.objects.select_related("vendor", "inventory")
                        .filter(ELIGIBLE_OFFER_Q)
                        .order_by("price", "id"),
                        to_attr="active_offers",
                    )
                )
                .order_by("-is_default", "id"),
            ),
            Prefetch(
                "media",
                queryset=ProductMedia.objects.filter(is_active=True).order_by(
                    "-is_primary", "display_order", "id"
                ),
            ),
        )
        .filter(
            moderation_status=ModerationStatus.APPROVED,
            is_active=True,
            merged_into__isnull=True,
            category__is_active=True,
        )
        .annotate(
            min_price=Min("variants__offers__price", filter=ELIGIBLE_VARIANT_OFFER_Q),
            max_price=Max("variants__offers__price", filter=ELIGIBLE_VARIANT_OFFER_Q),
        )
    )

    attr_type_map = {}
    if category_slug:
        cat = Category.objects.filter(slug=category_slug, is_active=True).first()
        if cat is None:
            return qs.none()
        qs = qs.filter(Q(category=cat) | Q(category__path__startswith=f"{cat.path}/"))
        for entry in get_effective_category_attributes(cat, active_only=True):
            attr_type_map[entry["attribute"].code] = entry["attribute"].data_type

    if brand_slug:
        qs = qs.filter(brand__slug=brand_slug, brand__is_active=True)

    # Offer-level EXISTS filter for price range & stock so multi-variant rows stay exact
    offer_sub = VendorOffer.objects.filter(
        ELIGIBLE_OFFER_Q,
        product_variant__product=OuterRef("pk"),
        product_variant__is_active=True,
    )
    has_offer_constraint = False
    if min_price is not None:
        offer_sub = offer_sub.filter(price__gte=min_price)
        has_offer_constraint = True
    if max_price is not None:
        offer_sub = offer_sub.filter(price__lte=max_price)
        has_offer_constraint = True
    if in_stock:
        offer_sub = offer_sub.filter(
            inventory__quantity_on_hand__gt=F("inventory__quantity_reserved")
        )
        has_offer_constraint = True
    if has_offer_constraint:
        qs = qs.filter(Exists(offer_sub))

    if attr_filters:
        qs = _apply_attribute_filters(qs, attr_filters, attr_type_map)

    search_query_obj = None
    if query:
        cleaned = query.strip()
        if cleaned:
            search_query_obj = SearchQuery(cleaned, config="english")
            qs = qs.filter(
                Q(search_vector=search_query_obj)
                | Q(normalized_title__icontains=cleaned.lower())
                | Q(slug__icontains=cleaned.lower())
                | Q(gtin__iexact=cleaned)
                | Q(mpn__iexact=cleaned)
                | Q(
                    variants__is_active=True,
                    variants__offers__status=OfferStatus.ACTIVE,
                    variants__offers__moderation_status=OfferModerationStatus.APPROVED,
                    variants__offers__vendor_sku__iexact=cleaned,
                )
            )

    qs = qs.distinct()

    if sort == "price_asc":
        return qs.order_by(F("min_price").asc(nulls_last=True), "id")
    if sort == "price_desc":
        return qs.order_by(F("min_price").desc(nulls_last=True), "id")
    if sort == "relevance" and search_query_obj is not None:
        return qs.annotate(
            search_rank=SearchRank(F("search_vector"), search_query_obj)
        ).order_by("-search_rank", "-published_at", "id")

    return qs.order_by("-published_at", "-created_at", "id")


def get_public_product_by_slug(slug):
    """Retrieve a single published, active canonical product by slug with eligible offers."""
    return list_public_products().filter(slug=slug).first()


def list_vendor_offers(vendor, *, status_filter=None, moderation_filter=None):
    """List commercial offers scoped strictly to a vendor."""
    qs = (
        VendorOffer.objects.select_related(
            "vendor", "product_variant__product", "inventory"
        )
        .filter(vendor=vendor)
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    if moderation_filter:
        qs = qs.filter(moderation_status=moderation_filter)
    return qs.order_by("-updated_at", "id")


def get_vendor_offer(vendor, offer_uuid):
    """Retrieve one vendor-scoped offer with inventory."""
    return (
        VendorOffer.objects.select_related("vendor", "product_variant__product", "inventory")
        .filter(vendor=vendor, public_id=offer_uuid)
        .first()
    )


def list_vendor_inventory(vendor, *, low_stock_only=False):
    """List Inventory rows strictly scoped to a vendor."""
    qs = Inventory.objects.select_related(
        "vendor_offer__product_variant__product"
    ).filter(vendor=vendor)
    if low_stock_only:
        qs = qs.filter(
            quantity_on_hand__lte=F("quantity_reserved") + F("low_stock_threshold")
        )
    return qs.order_by("vendor_offer__vendor_sku", "id")


def list_vendor_stock_movements(vendor, offer_uuid):
    """List immutable StockMovement ledger for one vendor offer."""
    return (
        StockMovement.objects.select_related("actor", "inventory__vendor_offer")
        .filter(vendor=vendor, inventory__vendor_offer__public_id=offer_uuid)
        .order_by("-created_at", "-id")
    )


def list_admin_offers(*, status_filter=None, moderation_filter=None, vendor_uuid=None):
    """List vendor offers across marketplace for platform moderation."""
    qs = VendorOffer.objects.select_related(
        "vendor", "product_variant__product", "inventory", "moderated_by"
    ).all()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if moderation_filter:
        qs = qs.filter(moderation_status=moderation_filter)
    if vendor_uuid:
        qs = qs.filter(vendor__public_id=vendor_uuid)
    return qs.order_by("-updated_at", "-id")


def search_canonical_products_for_vendor(*, query=None, gtin=None, category_slug=None):
    """Search existing approved canonical products before a vendor proposes a new product."""
    qs = list_public_products(category_slug=category_slug, query=query)
    if gtin:
        qs = qs.filter(gtin=gtin.strip())
    return qs


def list_vendor_product_proposals(vendor, *, status_filter=None):
    """List canonical product proposals submitted by a specific vendor organization."""
    qs = _product_detail_queryset().filter(proposed_by_vendor=vendor)
    if status_filter:
        qs = qs.filter(moderation_status=status_filter)
    return qs.order_by("-updated_at", "-id")


def get_vendor_product_proposal(vendor, product_uuid):
    """Retrieve one vendor-owned product proposal strictly scoped to vendor."""
    return _product_detail_queryset().filter(
        proposed_by_vendor=vendor, public_id=product_uuid
    ).first()


def list_admin_products(*, moderation_status=None, category_uuid=None):
    """List canonical products and vendor proposals for platform administration."""
    qs = _product_detail_queryset().all()
    if moderation_status:
        qs = qs.filter(moderation_status=moderation_status)
    if category_uuid:
        qs = qs.filter(category__public_id=category_uuid)
    return qs.order_by("-updated_at", "-id")


def get_admin_product(product_uuid):
    """Retrieve one canonical product or proposal by UUID for platform admin."""
    return _product_detail_queryset().filter(public_id=product_uuid).first()
