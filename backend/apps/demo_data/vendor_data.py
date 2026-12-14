"""Deterministic 100-vendor, 6-applicant, and 1,000-offer allocation plans for Stage 2D."""

from decimal import Decimal

from apps.demo_data.manifest import load_and_validate_manifest

INDIAN_COMMERCE_HUBS = (
    ("Bengaluru", "Karnataka", "560001"),
    ("Mumbai", "Maharashtra", "400001"),
    ("Hyderabad", "Telangana", "500081"),
    ("New Delhi", "Delhi", "110001"),
    ("Chennai", "Tamil Nadu", "600001"),
    ("Pune", "Maharashtra", "411001"),
    ("Ahmedabad", "Gujarat", "380009"),
    ("Kolkata", "West Bengal", "700001"),
    ("Jaipur", "Rajasthan", "302001"),
    ("Kochi", "Kerala", "682011"),
    ("Chandigarh", "Chandigarh", "160017"),
    ("Surat", "Gujarat", "395002"),
    ("Indore", "Madhya Pradesh", "452001"),
    ("Lucknow", "Uttar Pradesh", "226001"),
)

VERTICAL_STORE_PREFIXES = {
    "electronics-smartphones-accessories": ("Deccan Mobility", "Narmada Telecom", "Horizon Mobile"),
    "electronics-laptops-notebooks": (
        "CyberCity Compute",
        "Summit Workstations",
        "Vindhya Systems",
    ),
    "electronics-tablets-ereaders": ("SlateZone Retail", "Peninsula Tablets", "MetroTab Traders"),
    "electronics-televisions-monitors": ("Lumina Displays", "PrismScreen Hub", "Coastal Vision"),
    "electronics-audio-headphones-speakers": (
        "SoundWave Merchants",
        "AcousticCraft Mart",
        "Resonance Traders",
    ),
    "electronics-cameras-photography": (
        "ShutterPoint Depot",
        "OpticFrame Retail",
        "FocalBay Traders",
    ),
    "electronics-computer-peripherals": (
        "ClickMatrix Supplies",
        "ByteCraft Peripherals",
        "PortHub Traders",
    ),
    "electronics-home-appliances": ("ComfortHome Electrics", "Monsoon Living", "Kaveri Appliances"),
    "electronics-networking-smart-home": (
        "MeshLink Systems",
        "RouterBay Mart",
        "ConnectGrid Retail",
    ),
    "electronics-gaming-consoles-gear": (
        "PixelArena Retail",
        "ArcadeVault Traders",
        "Respawn Gear",
    ),
    "clothing-mens-apparel": ("Saffron Weave Men", "Deccan Loom Studio", "Avenue Thread"),
    "clothing-womens-apparel": ("Chanderi Boutique Co", "Vastra House", "NoorSilk Traders"),
    "clothing-kids-apparel": ("LittleSprout Apparels", "JuniorThread Mart", "CottonCub Retail"),
    "footwear-running-sports": ("StrideWorks India", "PaceTrail Traders", "SprintSole Hub"),
    "footwear-casual-sneakers": ("CobbleLane Retail", "UrbanStep Traders", "WalkStreet Co"),
    "footwear-formal-ethnic": ("RoyalTread Merchants", "ArtisanLeather Hub", "CraftSole India"),
    "beauty-skincare": ("PureAura Botanics", "VedaGlow Studio", "HerbalMist Traders"),
    "beauty-haircare-fragrance": ("ScentVault India", "BotanicElixir Co", "SilkenRoot Retail"),
    "home-kitchen-appliances": ("CulinaryNest Hub", "Bazaar Appliances", "TandoorTech Traders"),
    "home-cookware-living": ("HearthCraft Co", "BrassBamboo Living", "CopperPot Traders"),
    "sports-fitness-equipment": ("IronVault Athletics", "CoreGym Traders", "PulseEquip Hub"),
    "sports-outdoor-team": ("TrailEdge Sports", "SummitField Gear", "GroundForce Retail"),
    "accessories-watches": ("ChronoPoint Traders", "DialCraft Retail", "TickVault India"),
    "accessories-bags-luggage": ("NomadCarry Co", "PackRoute Traders", "VoyageGear Hub"),
    "grocery-pantry-beverages": ("Malabar Pantry Co", "Nilgiri Brews Mart", "SpiceGrove Traders"),
    "grocery-snacks-staples": ("HarvestBasket Mart", "DailyGrain Collective", "DeccanHarvest Co"),
}

BUSINESS_TYPES = (
    "private_limited",
    "llp",
    "partnership",
    "sole_proprietorship",
)

CARRIER_NAMES = (
    "Delhivery Demo Express",
    "BlueDart Synthetic Air",
    "XpressBees Standard",
    "DTDC Surface Demo",
)

SYNTHETIC_KYC_PDF_TEMPLATE = (
    b"%PDF-1.4\n"
    b"% CLICKBUY SYNTHETIC DEMO KYC PLACEHOLDER - NO LEGAL OR TAX VALIDITY\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] >> endobj\n"
    b"trailer << /Root 1 0 R >>\n%%EOF\n"
)

FIRST_NAMES = (
    "Aarav",
    "Ananya",
    "Rohan",
    "Priya",
    "Vikram",
    "Kavya",
    "Siddharth",
    "Neha",
    "Arjun",
    "Meera",
    "Karthik",
    "Divya",
    "Nikhil",
    "Pooja",
    "Rahul",
    "Shreya",
)
LAST_NAMES = (
    "Sharma",
    "Iyer",
    "Patel",
    "Reddy",
    "Nair",
    "Mehta",
    "Deshmukh",
    "Kulkarni",
    "Banerjee",
    "Menon",
    "Gupta",
    "Verma",
    "Rao",
    "Joshi",
    "Bose",
    "Sinha",
)


def build_synthetic_kyc_pdf_bytes(reg_code):
    """Return minimal PDF bytes clearly watermarked as non-legal synthetic demo data."""
    banner = f"% Synthetic Vendor Placeholder {reg_code} (Non-KYC Demo Artifact)\n".encode("ascii")
    return SYNTHETIC_KYC_PDF_TEMPLATE.replace(b"1 0 obj", banner + b"1 0 obj", 1)


def build_commercial_vendor_specs(*, manifest_path=None, architecture_doc_path=None):
    """Build exact 100 fictional Indian marketplace seller specs aligned with the manifest."""
    manifest = load_and_validate_manifest(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )["manifest"]

    specs = []
    idx = 0
    for vertical in manifest["vendor_distribution"]["vertical_allocation"]:
        root_slug = vertical["root_category_slug"]
        for sub in vertical["subcategories"]:
            leaf_slug = sub["slug"]
            prefixes = VERTICAL_STORE_PREFIXES[leaf_slug]
            for local_i in range(sub["vendors"]):
                idx += 1
                city, state, postal = INDIAN_COMMERCE_HUBS[(idx - 1) % len(INDIAN_COMMERCE_HUBS)]
                base_name = prefixes[local_i % len(prefixes)]
                store_name = f"{base_name} Store {idx:03d}"
                vendor_slug = f"demo-vendor-{idx:03d}"
                first = FIRST_NAMES[(idx - 1) % len(FIRST_NAMES)]
                last = LAST_NAMES[((idx - 1) // len(FIRST_NAMES)) % len(LAST_NAMES)]

                specs.append(
                    {
                        "external_id": vendor_slug,
                        "vendor_number": idx,
                        "root_category_slug": root_slug,
                        "primary_leaf_slug": leaf_slug,
                        "post_import_suspend": idx in (49, 50),  # 2 electronics vendors (20 offers)
                        "owner_email": f"owner.v{idx:03d}@vendor.clickbuy.example",
                        "owner_full_name": f"{first} {last} (Demo Seller {idx:03d})",
                        "owner_phone": f"+9190000{idx:05d}",
                        "application": {
                            "legal_name": f"{base_name} Retail LLP {idx:03d} (Demo)",
                            "store_name": store_name,
                            "desired_slug": vendor_slug,
                            "business_type": BUSINESS_TYPES[(idx - 1) % len(BUSINESS_TYPES)],
                            "registration_number": f"DEMO-SYNTH-V{idx:03d}",
                            "business_email": f"ops.v{idx:03d}@vendor.clickbuy.example",
                            "business_phone": f"+9191000{idx:05d}",
                            "country": "India",
                            "state": state,
                            "city": city,
                            "address_line": f"Plot {10 + idx}, Industrial Commerce Park, {city}",
                            "postal_code": postal,
                            "business_description": (
                                f"Fictional demo marketplace vendor specializing in {leaf_slug}."
                            ),
                            "applicant_designation": "Authorized Signatory",
                        },
                        "shipping_profile": {
                            "default_carrier_name": CARRIER_NAMES[(idx - 1) % len(CARRIER_NAMES)],
                            "handling_time_days": 1 + (idx % 2),
                            "estimated_delivery_min_days": 2,
                            "estimated_delivery_max_days": 5 + (idx % 3),
                            "shipping_origin_city": city,
                            "shipping_origin_state": state,
                            "shipping_origin_postal_code": postal,
                            "shipping_origin_country": "IN",
                            "support_email": f"dispatch.v{idx:03d}@vendor.clickbuy.example",
                            "support_phone": f"+9191000{idx:05d}",
                            "shipping_instructions": (
                                "Synthetic demo shipping schedule (standard parcel)."
                            ),
                            "is_active": True,
                        },
                    }
                )
    assert len(specs) == 100
    return specs


def build_onboarding_applicant_specs():
    """Build exact 6 onboarding-only applicants (4 awaiting review, 2 rejected; 0 vendors)."""
    target_states = (
        ("submitted", ""),
        ("submitted", ""),
        ("under_review", ""),
        ("info_requested", "Please clarify warehouse pickup timings in your demo profile."),
        ("rejected", "Synthetic demo rejection sample: incomplete demo placeholder submission."),
        (
            "rejected",
            "Synthetic demo rejection sample: duplicate store category verification needed.",
        ),
    )
    applicants = []
    for i, (target_status, note) in enumerate(target_states, start=1):
        city, state, postal = INDIAN_COMMERCE_HUBS[(10 + i) % len(INDIAN_COMMERCE_HUBS)]
        applicants.append(
            {
                "external_id": f"demo-applicant-{i:03d}",
                "target_status": target_status,
                "action_note": note,
                "applicant_email": f"applicant.q{i:03d}@vendor.clickbuy.example",
                "applicant_full_name": (
                    f"Applicant {FIRST_NAMES[i]} {LAST_NAMES[i]} (Demo Q{i:02d})"
                ),
                "applicant_phone": f"+9192000{i:05d}",
                "application": {
                    "legal_name": f"Pending Merchants Co {i:03d} (Demo)",
                    "store_name": f"Queue Merchants Hub {i:03d}",
                    "desired_slug": f"demo-pending-merchant-{i:03d}",
                    "business_type": BUSINESS_TYPES[i % len(BUSINESS_TYPES)],
                    "registration_number": f"DEMO-SYNTH-Q{i:03d}",
                    "business_email": f"queue.q{i:03d}@vendor.clickbuy.example",
                    "business_phone": f"+9193000{i:05d}",
                    "country": "India",
                    "state": state,
                    "city": city,
                    "address_line": f"Suite {200 + i}, Commerce Hub, {city}",
                    "postal_code": postal,
                    "business_description": (
                        "Synthetic onboarding workflow applicant (no live store)."
                    ),
                    "applicant_designation": "Founder",
                },
            }
        )
    return applicants


def build_deterministic_offer_plan(vendor_specs, approved_products_with_variants, staged_price_map):
    """
    Assign exactly 1,000 offers across 100 vendors (10/vendor) and 660 approved products.

    guarantees:
    - Each vendor receives 10 offers on 10 distinct canonical product variants.
    - Each approved product gets exact `planned_offer_count` (440x1 + 140x2 + 40x3 + 40x4 = 1000).
    - Every product slot matches a distinct vendor (no duplicate vendor_id on a product/variant).
    - Final offer status totals after 2 vendor suspensions:
      900 active (880 positive stock + 20 zero stock), 40 paused, 30 draft,
      20 suspended (owned by vendors 49 & 50), 10 archived.
    """
    vendor_slots_left = {v["external_id"]: 10 for v in vendor_specs}
    vendor_used_variants = {v["external_id"]: set() for v in vendor_specs}
    vendor_used_products = {v["external_id"]: set() for v in vendor_specs}
    vendor_by_root = {}
    vendor_by_leaf = {}
    for v in vendor_specs:
        vendor_by_root.setdefault(v["root_category_slug"], []).append(v["external_id"])
        vendor_by_leaf.setdefault(v["primary_leaf_slug"], []).append(v["external_id"])
    all_vendor_ids = [v["external_id"] for v in vendor_specs]

    # Sort multi-vendor products first so higher-arity (4, 3, 2) assign distinct vendors cleanly
    ordered_products = sorted(
        approved_products_with_variants,
        key=lambda p: (-int(p["planned_offer_count"]), p["slug"]),
    )

    assignments = []
    vendor_offer_seq = {v["external_id"]: 0 for v in vendor_specs}
    price_factors = (Decimal("0.96"), Decimal("1.00"), Decimal("1.04"), Decimal("1.08"))

    # Precompute circular cursors so distribution across vendors in same category is balanced
    cursor_by_pool = {}

    def _pick_vendor(pool_key, candidates, prod_id):
        start = cursor_by_pool.get(pool_key, 0)
        n = len(candidates)
        for offset in range(n):
            vid = candidates[(start + offset) % n]
            if vendor_slots_left[vid] > 0 and prod_id not in vendor_used_products[vid]:
                cursor_by_pool[pool_key] = (start + offset + 1) % n
                return vid
        return None

    for prod in ordered_products:
        k = int(prod["planned_offer_count"])
        variants = prod["variants"]
        root_slug = prod["root_category_slug"]
        leaf_slug = prod["category_slug"]
        base_price = Decimal(str(staged_price_map.get(prod["external_id"], "1999.00")))

        for slot_k in range(k):
            # Prefer leaf vendor -> root vertical vendor -> any remaining vendor with open slot
            chosen_vid = (
                _pick_vendor(f"leaf:{leaf_slug}", vendor_by_leaf.get(leaf_slug, []), prod["id"])
                or _pick_vendor(f"root:{root_slug}", vendor_by_root.get(root_slug, []), prod["id"])
                or _pick_vendor("global", all_vendor_ids, prod["id"])
            )
            if chosen_vid is None:
                raise ValueError(
                    f"Could not find eligible vendor for product '{prod['slug']}' slot {slot_k}."
                )

            # Pick default variant on single-offer or distribute across active variants cleanly
            var_obj = variants[slot_k % len(variants)]
            vendor_slots_left[chosen_vid] -= 1
            vendor_used_products[chosen_vid].add(prod["id"])
            vendor_used_variants[chosen_vid].add(var_obj.id)
            vendor_offer_seq[chosen_vid] += 1
            seq = vendor_offer_seq[chosen_vid]
            vnum = int(chosen_vid.split("-")[-1])

            price = (base_price * price_factors[slot_k % len(price_factors)]).quantize(
                Decimal("1.00")
            )
            if price <= Decimal("0.00"):
                price = Decimal("99.00")
            compare_at = (price * Decimal("1.15")).quantize(Decimal("1.00"))

            assignments.append(
                {
                    "external_id": f"offer-v{vnum:03d}-{seq:02d}",
                    "vendor_external_id": chosen_vid,
                    "product_external_id": prod["external_id"],
                    "variant": var_obj,
                    "vendor_sku": f"CB-V{vnum:03d}-{seq:02d}",
                    "price": price,
                    "compare_at_price": compare_at,
                    "handling_time_days": 1 + ((vnum + seq) % 3),
                    "min_order_qty": 1,
                    "max_order_qty": 5,
                    "is_suspended_vendor": vnum in (49, 50),
                }
            )

    assert len(assignments) == 1000
    assert all(rem == 0 for rem in vendor_slots_left.values())

    # Assign status and stock distributions deterministically:
    # - 20 belonging to suspended vendors (v049, v050) start ACTIVE, then vendor-suspended
    # - Remaining 980 offers split into: 880 active in-stock (incl 60 low stock),
    #   20 active out-of-stock (qty=0), 40 paused (stocked), 30 draft (stocked), 10 archived (qty=0)
    non_susp_indices = [i for i, a in enumerate(assignments) if not a["is_suspended_vendor"]]
    assert len(non_susp_indices) == 980

    for rank, idx in enumerate(non_susp_indices):
        item = assignments[idx]
        if rank < 880:
            item["target_status"] = "active"
            item["initial_quantity"] = 3 if rank < 60 else 15 + (rank % 36)
            item["low_stock_threshold"] = 5
        elif rank < 900:
            item["target_status"] = "active"
            item["initial_quantity"] = 0
            item["low_stock_threshold"] = 5
        elif rank < 940:
            item["target_status"] = "paused"
            item["initial_quantity"] = 12 + (rank % 10)
            item["low_stock_threshold"] = 5
        elif rank < 970:
            item["target_status"] = "draft"
            item["initial_quantity"] = 10 + (rank % 10)
            item["low_stock_threshold"] = 5
        else:
            item["target_status"] = "archived"
            item["initial_quantity"] = 0
            item["low_stock_threshold"] = 5

    for idx, item in enumerate(assignments):
        if item["is_suspended_vendor"]:
            item["target_status"] = "suspended"
            item["initial_quantity"] = 14 + (idx % 12)
            item["low_stock_threshold"] = 5

    return assignments
