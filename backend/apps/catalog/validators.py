"""Upload validation and storage path helpers for public canonical product media."""

import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

ALLOWED_PRODUCT_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_PRODUCT_IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
EXPECTED_IMAGE_FORMATS = {
    "jpg": {"JPEG"},
    "jpeg": {"JPEG"},
    "png": {"PNG"},
    "webp": {"WEBP"},
}


def product_media_upload_path(instance, filename):
    """Generate a non-guessable public media path scoped to the canonical product."""
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    allowed = getattr(
        settings, "PRODUCT_MEDIA_ALLOWED_EXTENSIONS", ALLOWED_PRODUCT_IMAGE_EXTENSIONS
    )
    if ext not in allowed:
        ext = "jpg"
    return f"catalog/products/{instance.product.public_id}/{uuid.uuid4().hex}.{ext}"


def validate_product_image(uploaded_file):
    """Validate uploaded product image size, extension, MIME type, and Pillow image integrity."""
    if uploaded_file is None:
        raise ValidationError("An image file is required.")

    max_bytes = getattr(settings, "PRODUCT_MEDIA_MAX_BYTES", 5 * 1024 * 1024)
    if uploaded_file.size <= 0:
        raise ValidationError("Uploaded image file cannot be empty.")
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"Image exceeds maximum allowed limit of {max_bytes} bytes.")

    raw_name = uploaded_file.name or ""
    if "\x00" in raw_name:
        raise ValidationError("Invalid image filename.")

    ext = os.path.splitext(raw_name)[1].lower().lstrip(".")
    allowed_exts = getattr(
        settings, "PRODUCT_MEDIA_ALLOWED_EXTENSIONS", ALLOWED_PRODUCT_IMAGE_EXTENSIONS
    )
    if ext not in allowed_exts:
        raise ValidationError(
            f"Unsupported image extension '.{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    allowed_types = getattr(
        settings, "PRODUCT_MEDIA_ALLOWED_CONTENT_TYPES", ALLOWED_PRODUCT_IMAGE_MIME_TYPES
    )
    if content_type and content_type not in allowed_types:
        raise ValidationError(f"Unsupported image content type '{content_type}'.")

    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    try:
        uploaded_file.seek(0)
        try:
            img = Image.open(uploaded_file)
            img.verify()
            img_format = (img.format or "").upper()
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise ValidationError("Uploaded file is not a valid image.") from exc

        if img_format not in EXPECTED_IMAGE_FORMATS.get(ext, set()):
            raise ValidationError("Image file content does not match its extension.")
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(pos)
