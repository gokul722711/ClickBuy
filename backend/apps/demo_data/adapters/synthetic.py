"""Deterministic synthetic product generator tailored for ClickBuy Indian demo catalogue."""

import random

from .base import BaseSourceAdapter, ExtractionResult, RawSourceRecord

# Per-leaf-category Indian market templates: (brand, series, descriptors, price_range_inr)
CATEGORY_TEMPLATES = {
    "electronics-smartphones-accessories": (
        "aethertech",
        "Nova",
        (
            "5G AMOLED Smartphone",
            "Pro Max 5G Handset",
            "Edge Fast-Charge Charger",
            "GaN USB-C Power Hub",
            "MagSafe Leather Back Case",
        ),
        (899, 64999),
    ),
    "electronics-laptops-notebooks": (
        "voltpeak",
        "AeroBook",
        (
            "Thin & Light Ultrabook",
            "Creator OLED Notebook",
            "Pro Workstation Laptop",
            "Student Compact Notebook",
        ),
        (34990, 129990),
    ),
    "electronics-tablets-ereaders": (
        "aethertech",
        "TabSlate",
        ("FHD Learning Tablet", "Stylus Pro Pad", "E-Ink Reader Classic", "LTE Family Tablet"),
        (11999, 54999),
    ),
    "electronics-televisions-monitors": (
        "voltpeak",
        "LuminaView",
        (
            "4K QLED Smart TV",
            "144Hz Gaming Monitor",
            "IPS Office Display",
            "USB-C Designer Monitor",
        ),
        (11499, 79999),
    ),
    "electronics-audio-headphones-speakers": (
        "aethertech",
        "Resonance",
        (
            "ANC Wireless Headphones",
            "TWS Bluetooth Earbuds",
            "Dolby Soundbar 2.1",
            "Portable Party Speaker",
        ),
        (1499, 24999),
    ),
    "electronics-cameras-photography": (
        "aethertech",
        "Optix",
        (
            "Mirrorless Vlogging Camera",
            "Action Cam 4K",
            "Carbon Fiber Tripod Kit",
            "Prime 50mm Creator Lens",
        ),
        (3999, 84999),
    ),
    "electronics-computer-peripherals": (
        "voltpeak",
        "KeyForge",
        (
            "Hot-Swap Mechanical Keyboard",
            "Ergonomic Wireless Mouse",
            "7-in-1 USB-C Dock",
            "Full HD Webcam Pro",
        ),
        (1299, 14999),
    ),
    "electronics-home-appliances": (
        "voltpeak",
        "Crestline",
        (
            "True HEPA Air Purifier",
            "Inverter Robot Vacuum",
            "Smart Dry Iron",
            "Instant Water Geyser",
        ),
        (2499, 28999),
    ),
    "electronics-networking-smart-home": (
        "aethertech",
        "MeshLink",
        (
            "Wi-Fi 6 Dual-Band Router",
            "Tri-Band Mesh Node",
            "Smart Wi-Fi Plug 16A",
            "Indoor Pan-Tilt Security Cam",
        ),
        (1199, 16999),
    ),
    "electronics-gaming-consoles-gear": (
        "voltpeak",
        "PixelArena",
        (
            "Wireless Hall-Effect Controller",
            "Haptic Gaming Headset",
            "Console Cooling Stand",
            "Capture Card 4K60",
        ),
        (2499, 44999),
    ),
    "clothing-mens-apparel": (
        "loomcraft",
        "Heritage",
        (
            "Supima Cotton Polo",
            "Linen Mandarin Kurta",
            "Slim Chino Trousers",
            "Oxford Button-Down Shirt",
        ),
        (799, 3499),
    ),
    "clothing-womens-apparel": (
        "loomcraft",
        "Saffron",
        (
            "Chanderi Cotton Kurti",
            "Relaxed Linen Shirt",
            "Pleated Midi Dress",
            "High-Rise Wide Jeans",
        ),
        (999, 4499),
    ),
    "clothing-kids-apparel": (
        "loomcraft",
        "JuniorWeave",
        (
            "Organic Cotton Tee Set",
            "Festive Ethnic Kurta Set",
            "Fleece Zip Hoodie",
            "Stretch Denim Shorts",
        ),
        (599, 1999),
    ),
    "footwear-running-sports": (
        "loomcraft",
        "StrideMax",
        (
            "Carbon Cushion Marathon Shoe",
            "Trail Grip Runner",
            "Breathable Mesh Trainer",
            "Gym Cross-Training Shoe",
        ),
        (1999, 6999),
    ),
    "footwear-casual-sneakers": (
        "loomcraft",
        "StreetLow",
        (
            "Canvas Everyday Sneaker",
            "Vegan Court Low-Top",
            "Slip-On Travel Knit Shoe",
            "Retro Suede Trainer",
        ),
        (1499, 4499),
    ),
    "footwear-formal-ethnic": (
        "loomcraft",
        "RoyalTread",
        (
            "Handcrafted Leather Derby",
            "Kolhapuri Artisan Sandal",
            "Suede Penny Loafer",
            "Festive Jutti Pair",
        ),
        (1799, 5999),
    ),
    "beauty-skincare": (
        "purebotanics",
        "GlowVeda",
        (
            "Niacinamide 10% Face Serum",
            "SPF 50 Matte Sunscreen Gel",
            "Ceramide Barrier Moisturizer",
            "Vitamin C Daily Cleanser",
        ),
        (349, 1699),
    ),
    "beauty-haircare-fragrance": (
        "purebotanics",
        "AuraMist",
        (
            "Rosemary Scalp Hair Oil",
            "Keratin Repair Shampoo",
            "Cedarwood Eau De Parfum",
            "Oud Amber Body Mist",
        ),
        (399, 2999),
    ),
    "home-kitchen-appliances": (
        "voltpeak",
        "ChefCraft",
        (
            "750W Mixer Grinder",
            "Digital Air Fryer 4.5L",
            "Stainless Electric Kettle",
            "Cold Press Slow Juicer",
        ),
        (1499, 12999),
    ),
    "home-cookware-living": (
        "purebotanics",
        "HearthStone",
        (
            "Tri-Ply Stainless Kadhai",
            "Cast Iron Dosa Tawa",
            "Borosilicate Lunch Box Set",
            "Handwoven Cotton Bedsheet",
        ),
        (699, 4999),
    ),
    "sports-fitness-equipment": (
        "voltpeak",
        "IronPulse",
        (
            "Hex Rubber Dumbbell Pair",
            "TPE Non-Slip Yoga Mat",
            "Adjustable Skipping Rope",
            "Resistance Band Kit",
        ),
        (499, 8999),
    ),
    "sports-outdoor-team": (
        "voltpeak",
        "TrailEdge",
        (
            "Kashmir Willow Cricket Bat",
            "FIFA Size 5 Match Football",
            "Graphite Badminton Racquet",
            "Waterproof Hiking Daypack",
        ),
        (799, 6499),
    ),
    "accessories-watches": (
        "loomcraft",
        "ChronoVault",
        (
            "Minimalist Quartz Dress Watch",
            "Stainless Chronograph Watch",
            "Solar Field Strap Watch",
            "Classic Mesh Dial Watch",
        ),
        (1999, 14999),
    ),
    "accessories-bags-luggage": (
        "loomcraft",
        "NomadPack",
        (
            "30L Anti-Theft Laptop Backpack",
            "Polycarbonate Cabin Trolley",
            "Full-Grain Weekender Duffel",
            "Crossbody Tech Sling",
        ),
        (1299, 8999),
    ),
    "grocery-pantry-beverages": (
        "purebotanics",
        "MalabarRoot",
        (
            "Single-Origin Filter Coffee",
            "Nilgiri First-Flush Green Tea",
            "Organic Raw Forest Honey",
            "Cold-Pressed Extra Virgin Olive Oil",
        ),
        (249, 1499),
    ),
    "grocery-snacks-staples": (
        "purebotanics",
        "HarvestBasket",
        (
            "Roasted California Almonds",
            "Cold-Milled Organic Besan",
            "Spiced Masala Makhana Pack",
            "Himalayan Pink Rock Salt",
        ),
        (149, 1199),
    ),
}

EDITIONS = ("Core", "Lite", "Plus", "Pro", "Studio", "Essential", "Edition", "Select")


class SyntheticProductAdapter(BaseSourceAdapter):
    """Deterministic Indian-market synthetic generator filling verified/substituted slots."""

    source_id = "synthetic_and_pillow_studio"

    def __init__(self, *, seed=20261214):
        self.seed = seed

    def _build_specs_and_variants(self, rng, cat_slug, idx):
        if cat_slug == "electronics-smartphones-accessories":
            specs = {
                "warranty_months": rng.choice((12, 18, 24)),
                "weight_grams": rng.randint(165, 235),
                "battery_mah": rng.choice((4500, 5000, 5500, 6000)),
                "supports_5g": idx % 5 != 0,
            }
            variants = [
                {"color": "obsidian_black", "storage_gb": "128"},
                {"color": "glacier_silver", "storage_gb": "256"},
            ]
            if idx % 3 == 0:
                variants.append({"color": "midnight_blue", "storage_gb": "512"})
            return specs, variants

        if cat_slug.startswith("electronics-"):
            specs = {
                "warranty_months": rng.choice((12, 24, 36)),
                "weight_grams": rng.randint(180, 4800),
            }
            variants = [{"color": "obsidian_black"}]
            if idx % 2 == 0:
                variants.append({"color": "glacier_silver"})
            return specs, variants

        if cat_slug.startswith("clothing-"):
            material = rng.choice(
                (
                    "100% Combed Cotton",
                    "Cotton Linen Blend",
                    "Organic French Terry",
                    "Breathable Viscose",
                )
            )
            specs = {"material": material}
            variants = [
                {"color": "obsidian_black", "size": "m"},
                {"color": "midnight_blue", "size": "l"},
            ]
            if idx % 3 == 0:
                variants.append({"color": "glacier_silver", "size": "xl"})
            return specs, variants

        if cat_slug.startswith("footwear-"):
            specs = {}
            variants = [
                {"color": "obsidian_black", "shoe_size_uk": "uk_8"},
                {"color": "glacier_silver", "shoe_size_uk": "uk_9"},
            ]
            if idx % 3 == 0:
                variants.append({"color": "midnight_blue", "shoe_size_uk": "uk_10"})
            return specs, variants

        if cat_slug.startswith("beauty-"):
            specs = {
                "volume_ml": rng.choice((30, 50, 100, 150, 200, 250)),
                "skin_type": rng.choice(("all", "dry", "oily", "sensitive")),
            }
            return specs, [{}]

        if cat_slug.startswith("home-"):
            specs = {"warranty_months": rng.choice((12, 24))}
            variants = [{"color": "obsidian_black"}]
            if idx % 3 == 0:
                variants.append({"color": "glacier_silver"})
            return specs, variants

        if cat_slug.startswith("sports-"):
            specs = {"weight_grams": rng.randint(250, 8000)}
            variants = [{"color": "obsidian_black"}]
            if idx % 2 == 0:
                variants.append({"color": "midnight_blue"})
            return specs, variants

        if cat_slug.startswith("accessories-"):
            specs = {"warranty_months": rng.choice((12, 24))}
            variants = [{"color": "obsidian_black"}]
            if idx % 2 == 0:
                variants.append({"color": "glacier_silver"})
            return specs, variants

        # grocery-*
        specs = {
            "net_weight_grams": rng.choice((100, 200, 250, 500, 1000)),
            "shelf_life_months": rng.choice((6, 9, 12, 18, 24)),
        }
        return specs, [{}]

    def generate_slot_records(
        self,
        *,
        slot_allocations,
        retrieved_at,
        rights_decision,
    ):
        """
        Deterministically generate exact slot records requested by stage reconciliation.

        Each item in `slot_allocations` is a tuple:
        (category_slug, slot_index, planned_source_id, substitution_reason).
        """
        records = []
        for cat_slug, slot_idx, planned_source_id, sub_reason in slot_allocations:
            brand_slug, series, descriptors, (p_min, p_max) = CATEGORY_TEMPLATES[cat_slug]
            rng = random.Random(f"{self.seed}:{cat_slug}:{slot_idx}")

            desc = descriptors[slot_idx % len(descriptors)]
            edition = EDITIONS[(slot_idx // len(descriptors)) % len(EDITIONS)]
            series_num = 100 + slot_idx
            model_name = f"{series} {series_num} {edition}"
            raw_title = f"{brand_slug.title()} {model_name} {desc}"

            specs, variants = self._build_specs_and_variants(rng, cat_slug, slot_idx)
            step = max(50, (p_max - p_min) // 20)
            price_val = p_min + ((rng.randint(0, 19)) * step)
            price_str = f"{price_val - (price_val % 100) + 99}.00"

            ext_id = f"syn-{cat_slug}-{slot_idx:04d}"
            substituted = planned_source_id != self.source_id

            records.append(
                RawSourceRecord(
                    source_id=self.source_id,
                    source_name="ClickBuy Synthetic Product Generator",
                    source_record_id=ext_id,
                    source_url="",
                    retrieved_at=retrieved_at,
                    classification="synthetic",
                    raw_title=raw_title,
                    raw_description=(
                        f"Synthetically generated demo catalog listing for {raw_title}. "
                        "Specifications and reference INR pricing are synthetic demo values, "
                        "not real OEM manufacturer claims."
                    ),
                    raw_short_description=f"{raw_title} — synthetic ClickBuy demo specification.",
                    category_slug=cat_slug,
                    brand_slug=brand_slug,
                    source_brand=brand_slug.title(),
                    model_name=model_name,
                    model_number="",
                    gtin="",
                    mpn="",
                    specifications=specs,
                    variant_candidates=variants,
                    reference_price_inr=price_str,
                    raw_image_url="",
                    raw_image_license=rights_decision.image_license,
                    metadata_license=rights_decision.metadata_license,
                    metadata_approval_status="verified",
                    image_approval_status="verified",
                    attribution_text="",
                    allow_image_download=False,
                    raw_payload={"slot": slot_idx, "planned_source": planned_source_id},
                    substituted_from_source=planned_source_id if substituted else "",
                    substitution_reason=sub_reason if substituted else "",
                )
            )

        return ExtractionResult(
            source_id=self.source_id,
            records=records,
            substituted_count=sum(1 for r in records if r.substituted_from_source),
            status="ok",
            notes=rights_decision.decision_reason,
        )
