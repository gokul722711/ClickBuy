"""Stage 2B image generation, binary verification against ProductMedia rules, and staging."""

import hashlib
import io
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageDraw, UnidentifiedImageError

from apps.catalog.validators import validate_product_image

MIN_IMAGE_EDGE_PX = 600
MAX_IMAGE_EDGE_PX = 4096
MIN_ASPECT_RATIO = 0.5
MAX_ASPECT_RATIO = 2.0

VERTICAL_PALETTES = {
    "electronics": ((24, 34, 56), (64, 156, 255)),
    "clothing-apparel": ((48, 36, 52), (218, 134, 168)),
    "footwear": ((28, 46, 44), (72, 199, 165)),
    "beauty-cosmetics": ((62, 34, 48), (235, 168, 188)),
    "home-kitchen": ((46, 40, 32), (219, 165, 92)),
    "sports-fitness": ((22, 42, 32), (88, 214, 141)),
    "watches-bags-accessories": ((36, 36, 44), (189, 173, 130)),
    "grocery-lifestyle": ((32, 48, 28), (168, 206, 98)),
}


class ImageStagingError(Exception):
    """Raised when an image fails Stage 2B or ClickBuy ProductMedia validation."""


def validate_and_inspect_image_bytes(raw_bytes, *, filename, content_type):
    """
    Validate binary image against ClickBuy `validate_product_image` plus Stage 2B checks.

    Returns (width, height, format_str, sha256_hex).
    """
    if not raw_bytes:
        raise ImageStagingError("Image payload is empty (0 bytes).")

    uploaded = SimpleUploadedFile(filename, raw_bytes, content_type=content_type)
    try:
        validate_product_image(uploaded)
    except ValidationError as exc:
        raise ImageStagingError("; ".join(exc.messages)) from exc

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            width, height = img.size
            img_format = (img.format or "").upper()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageStagingError(f"Unable to decode image payload: {exc}") from exc

    if width < MIN_IMAGE_EDGE_PX or height < MIN_IMAGE_EDGE_PX:
        raise ImageStagingError(
            f"Image dimensions {width}x{height} below minimum {MIN_IMAGE_EDGE_PX}px."
        )
    if width > MAX_IMAGE_EDGE_PX or height > MAX_IMAGE_EDGE_PX:
        raise ImageStagingError(
            f"Image dimensions {width}x{height} exceed maximum {MAX_IMAGE_EDGE_PX}px."
        )

    ratio = width / float(height)
    if ratio < MIN_ASPECT_RATIO or ratio > MAX_ASPECT_RATIO:
        raise ImageStagingError(
            f"Image aspect ratio {ratio:.2f} outside permitted "
            f"[{MIN_ASPECT_RATIO}, {MAX_ASPECT_RATIO}]."
        )

    digest = hashlib.sha256(raw_bytes).hexdigest()
    return width, height, img_format, digest


def render_studio_webp_bytes(*, root_category_slug, product_slug, brand_name, title_text):
    """Render a deterministic 800x800 procedural studio product WebP card via Pillow."""
    bg_rgb, accent_rgb = VERTICAL_PALETTES.get(root_category_slug, ((32, 36, 44), (120, 175, 230)))
    img = Image.new("RGB", (800, 800), color=bg_rgb)
    draw = ImageDraw.Draw(img)

    # Geometric frame and accent card
    draw.rectangle((36, 36, 764, 764), outline=accent_rgb, width=4)
    draw.rectangle((64, 88, 736, 108), fill=accent_rgb)
    draw.rectangle((140, 210, 660, 560), outline=(235, 238, 245), width=2)

    safe_brand = (brand_name or "CLICKBUY DEMO")[:32].upper()
    safe_title = (title_text or product_slug)[:48]
    draw.text((70, 128), safe_brand, fill=(240, 244, 248))
    draw.text((70, 160), root_category_slug.upper(), fill=accent_rgb)
    draw.text((170, 360), safe_title, fill=(248, 250, 252))
    draw.text((70, 695), "SYNTHETIC DEMO STUDIO RENDER — CLICKBUY", fill=(200, 210, 224))

    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85, method=4)
    return buf.getvalue()


def normalize_to_webp_bytes(raw_bytes):
    """Decode validated downloaded raster image bytes and re-encode to RGB WebP."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            rgb = img.convert("RGB")
            rgb.thumbnail((1200, 1200))
            if min(rgb.size) < MIN_IMAGE_EDGE_PX:
                raise ImageStagingError(
                    f"Source image too small ({rgb.size[0]}x{rgb.size[1]}) "
                    f"for {MIN_IMAGE_EDGE_PX}px stage gate."
                )
            buf = io.BytesIO()
            rgb.save(buf, format="WEBP", quality=85, method=4)
            return buf.getvalue()
    except ImageStagingError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageStagingError(f"Failed normalizing downloaded image to WebP: {exc}") from exc


def stage_product_image(
    *,
    staging_root,
    product_external_id,
    root_category_slug,
    product_slug,
    brand_name,
    title_text,
    downloaded_bytes=None,
    downloaded_filename="",
    downloaded_content_type="",
    source_id="synthetic_and_pillow_studio",
    image_url="",
    image_license="Internal Pillow procedural WebP render",
    image_approval_status="verified",
    attribution_text="",
):
    """
    Validate/normalize image payload (or generate studio WebP) and save atomically.
    """
    images_dir = Path(staging_root) / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    original_sha256 = ""
    effective_source = source_id
    effective_license = image_license
    effective_status = image_approval_status
    effective_attr = attribution_text

    if downloaded_bytes is not None:
        _, _, _, original_sha256 = validate_and_inspect_image_bytes(
            downloaded_bytes,
            filename=downloaded_filename or "source.jpg",
            content_type=downloaded_content_type or "image/jpeg",
        )
        webp_bytes = normalize_to_webp_bytes(downloaded_bytes)
    else:
        webp_bytes = render_studio_webp_bytes(
            root_category_slug=root_category_slug,
            product_slug=product_slug,
            brand_name=brand_name,
            title_text=title_text,
        )
        original_sha256 = hashlib.sha256(webp_bytes).hexdigest()
        effective_source = "synthetic_and_pillow_studio"
        effective_license = "Internal Pillow procedural WebP render"
        effective_status = "verified"
        effective_attr = ""

    normalized_filename = f"{product_external_id}_primary.webp"
    width, height, img_format, normalized_sha256 = validate_and_inspect_image_bytes(
        webp_bytes,
        filename=normalized_filename,
        content_type="image/webp",
    )

    dest_name = f"{product_external_id}__{normalized_sha256[:12]}.webp"
    rel_path = f"images/{dest_name}"
    dest_path = images_dir / dest_name
    tmp_path = images_dir / f"{dest_name}.tmp"
    tmp_path.write_bytes(webp_bytes)
    tmp_path.replace(dest_path)

    return {
        "product_external_id": product_external_id,
        "relative_path": rel_path,
        "filename": dest_name,
        "mime_type": "image/webp",
        "format": img_format,
        "width": width,
        "height": height,
        "file_size_bytes": len(webp_bytes),
        "original_sha256": original_sha256,
        "normalized_sha256": normalized_sha256,
        "source_id": effective_source,
        "source_image_url": image_url,
        "image_license": effective_license,
        "image_approval_status": effective_status,
        "attribution_text": effective_attr,
        "is_primary": True,
        "display_order": 0,
    }
