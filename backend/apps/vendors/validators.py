"""Upload validation and private storage helpers for vendor onboarding documents."""

import os
import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from PIL import Image, UnidentifiedImageError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def get_private_storage():
    """Return Django's configured private storage backend (never public MEDIA_URL)."""
    return storages["private"]


def vendor_document_upload_path(instance, filename):
    """Generate a non-guessable storage path without trusting client filenames."""
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    allowed = getattr(
        settings, "VENDOR_DOCUMENT_ALLOWED_EXTENSIONS", {"pdf", "png", "jpg", "jpeg"}
    )
    if ext not in allowed:
        ext = "bin"
    return f"vendor-applications/{instance.application.public_id}/{uuid.uuid4().hex}.{ext}"


def sanitize_original_filename(filename):
    """Extract a safe display basename stripped of path traversal and control characters."""
    basename = os.path.basename((filename or "").replace("\\", "/")).strip()
    cleaned = SAFE_FILENAME_RE.sub("_", basename).strip("._")
    return (cleaned or "document")[:255]


def validate_uploaded_document(uploaded_file):
    """Validate file size, extension, declared content type, and actual file header/content."""
    if uploaded_file is None:
        raise ValidationError("A document file is required.")

    max_bytes = getattr(settings, "VENDOR_DOCUMENT_MAX_BYTES", 5 * 1024 * 1024)
    if uploaded_file.size <= 0:
        raise ValidationError("Uploaded file cannot be empty.")
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"File size exceeds maximum allowed limit of {max_bytes} bytes.")

    raw_name = uploaded_file.name or ""
    if "\x00" in raw_name:
        raise ValidationError("Invalid filename.")

    ext = os.path.splitext(raw_name)[1].lower().lstrip(".")
    allowed_exts = getattr(
        settings,
        "VENDOR_DOCUMENT_ALLOWED_EXTENSIONS",
        {"pdf", "png", "jpg", "jpeg"},
    )
    if ext not in allowed_exts:
        raise ValidationError(
            f"Unsupported file extension '.{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    allowed_types = getattr(
        settings,
        "VENDOR_DOCUMENT_ALLOWED_CONTENT_TYPES",
        {"application/pdf", "image/png", "image/jpeg"},
    )
    if content_type and content_type not in allowed_types:
        raise ValidationError(f"Unsupported content type '{content_type}'.")

    # Verify file magic bytes / image structure to prevent extension spoofing
    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    try:
        uploaded_file.seek(0)
        if ext == "pdf":
            header = uploaded_file.read(5)
            if header != b"%PDF-":
                raise ValidationError("File content does not match a valid PDF document.")
        else:
            try:
                img = Image.open(uploaded_file)
                img.verify()
                img_format = (img.format or "").upper()
            except (UnidentifiedImageError, OSError, SyntaxError) as exc:
                raise ValidationError("Uploaded file is not a valid image.") from exc

            expected_formats = {"png": {"PNG"}, "jpg": {"JPEG"}, "jpeg": {"JPEG"}}
            if img_format not in expected_formats.get(ext, set()):
                raise ValidationError("Image format does not match the file extension.")
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(pos)

    resolved_type = content_type or (
        "application/pdf"
        if ext == "pdf"
        else ("image/png" if ext == "png" else "image/jpeg")
    )
    return {
        "original_filename": sanitize_original_filename(raw_name),
        "content_type": resolved_type,
        "file_size": uploaded_file.size,
    }
