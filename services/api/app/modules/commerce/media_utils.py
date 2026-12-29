"""Shared helpers for Commerce media validation (magic bytes + Pillow <=25MP + EXIF strip + WebP thumbnail), bounded metadata LRU cache, and CMS safety."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import re
import secrets
import threading
import time
from typing import Any

from PIL import Image, ImageOps

from app.core.config import Settings
from app.core.errors import AppServiceError

Image.MAX_IMAGE_PIXELS = 25_000_000
MAX_PRODUCT_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_DIM = 12_000
_ALLOWED_IMAGE_FORMATS = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}
_HTML_SCRIPT_RE = re.compile(r"<\s*(?:script|iframe|object|embed|svg|style|link|meta)\b|javascript:|on[a-z]+\s*=", re.IGNORECASE)


def sanitize_cms_value(value: Any, *, depth: int = 0) -> Any:
    """Recursively reject arbitrary HTML/script tags and unsafe URLs inside structured CMS payloads."""
    if depth > 6:
        raise AppServiceError(422, "CMS_DEPTH_EXCEEDED", "Cấu trúc nội dung trang quá sâu.")
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if _HTML_SCRIPT_RE.search(value):
            raise AppServiceError(
                422,
                "CMS_UNSAFE_CONTENT",
                "Nội dung website không cho phép chèn mã script, iframe hoặc thuộc tính HTML nguy hiểm.",
            )
        if value.strip().lower().startswith(("javascript:", "vbscript:", "data:text/html")):
            raise AppServiceError(422, "CMS_UNSAFE_URL", "Đường dẫn nội dung không hợp lệ.")
        return value[:4000]
    if isinstance(value, list):
        if len(value) > 50:
            raise AppServiceError(422, "CMS_TOO_MANY_ITEMS", "Số lượng phần tử vượt quá giới hạn.")
        return [sanitize_cms_value(item, depth=depth + 1) for item in value]
    if isinstance(value, dict):
        if len(value) > 40:
            raise AppServiceError(422, "CMS_TOO_MANY_FIELDS", "Số lượng trường vượt quá giới hạn.")
        return {
            str(k)[:80]: sanitize_cms_value(v, depth=depth + 1)
            for k, v in value.items()
        }
    raise AppServiceError(422, "CMS_INVALID_TYPE", "Kiểu dữ liệu nội dung không hợp lệ.")


def store_validated_commerce_image(
    *,
    settings: Settings,
    raw_bytes: bytes,
    subdir: str = "products",
) -> tuple[str, str, str, int, str, int, int]:
    """Validate image magic bytes & dimensions, strip EXIF via re-encoding, and write main + 480px WebP thumbnail.

    Returns (storage_relpath, thumbnail_relpath, mime_type, size_bytes, sha256_hex, width, height).
    """
    if not raw_bytes or len(raw_bytes) > MAX_PRODUCT_IMAGE_BYTES:
        raise AppServiceError(413, "IMAGE_TOO_LARGE", "Ảnh sản phẩm phải nhỏ hơn hoặc bằng 8 MB.")
    if raw_bytes.lstrip()[:256].lower().startswith((b"<svg", b"<?xml", b"<!doctype", b"<html")):
        raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ chấp nhận ảnh JPG, PNG hoặc WebP.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img_probe:
            fmt = (img_probe.format or "").upper()
            if fmt not in _ALLOWED_IMAGE_FORMATS:
                raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ chấp nhận ảnh JPG, PNG hoặc WebP.")
            img_probe.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            w, h = img.size
            if w <= 0 or h <= 0 or w > MAX_IMAGE_DIM or h > MAX_IMAGE_DIM or w * h > 25_000_000:
                raise AppServiceError(415, "IMAGE_DIMENSIONS_UNSAFE", "Kích thước ảnh vượt giới hạn an toàn.")
            normalized = ImageOps.exif_transpose(img).convert("RGBA" if fmt == "PNG" else "RGB")
            main_buf = io.BytesIO()
            normalized.save(main_buf, format="WEBP", quality=86, method=4)
            main_bytes = main_buf.getvalue()

            thumb = normalized.copy()
            thumb.thumbnail((480, 480))
            thumb_buf = io.BytesIO()
            thumb.save(thumb_buf, format="WEBP", quality=80, method=4)
            thumb_bytes = thumb_buf.getvalue()
    except AppServiceError:
        raise
    except Exception:
        raise AppServiceError(415, "INVALID_IMAGE_FILE", "Tệp ảnh không hợp lệ hoặc đã bị hỏng.") from None

    root = settings.commerce_storage_dir.resolve()
    target_dir = (root / subdir).resolve()
    target_dir.relative_to(root)
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = secrets.token_hex(12)
    main_rel = f"{subdir}/{stem}.webp"
    thumb_rel = f"{subdir}/{stem}_thumb.webp"
    (root / main_rel).write_bytes(main_bytes)
    (root / thumb_rel).write_bytes(thumb_bytes)
    sha256 = hashlib.sha256(main_bytes).hexdigest()
    return main_rel, thumb_rel, "image/webp", len(main_bytes), sha256, int(w), int(h)


def resolve_safe_commerce_path(settings: Settings, relpath: str) -> Path:
    root = settings.commerce_storage_dir.resolve()
    target = (root / relpath).resolve()
    target.relative_to(root)
    return target


@dataclass(frozen=True)
class CachedMediaEntry:
    storage_relpath: str
    thumbnail_relpath: str
    mime_type: str
    sha256_hex: str
    is_public_online: bool = False


_MEDIA_CACHE_LOCK = threading.Lock()
_MEDIA_CACHE_MAX_ENTRIES = 4096
_MEDIA_CACHE_TTL_SEC = 120.0
_MEDIA_METADATA_CACHE: OrderedDict[tuple[str, str, str], tuple[float, CachedMediaEntry]] = OrderedDict()


def get_cached_media_entry(
    settings: Settings,
    *,
    source_namespace: str,
    media_id: str,
) -> CachedMediaEntry | None:
    key = (str(settings.commerce_storage_dir), source_namespace, media_id)
    now = time.monotonic()
    with _MEDIA_CACHE_LOCK:
        item = _MEDIA_METADATA_CACHE.get(key)
        if item is None:
            return None
        expires_at, entry = item
        if expires_at <= now:
            _MEDIA_METADATA_CACHE.pop(key, None)
            return None
        _MEDIA_METADATA_CACHE.move_to_end(key)
        return entry


def set_cached_media_entry(
    settings: Settings,
    *,
    source_namespace: str,
    media_id: str,
    entry: CachedMediaEntry,
) -> None:
    key = (str(settings.commerce_storage_dir), source_namespace, media_id)
    expires_at = time.monotonic() + _MEDIA_CACHE_TTL_SEC
    with _MEDIA_CACHE_LOCK:
        if key in _MEDIA_METADATA_CACHE:
            _MEDIA_METADATA_CACHE.move_to_end(key)
        _MEDIA_METADATA_CACHE[key] = (expires_at, entry)
        while len(_MEDIA_METADATA_CACHE) > _MEDIA_CACHE_MAX_ENTRIES:
            _MEDIA_METADATA_CACHE.popitem(last=False)


def invalidate_media_cache(
    *,
    source_namespace: str | None = None,
    media_id: str | None = None,
) -> None:
    with _MEDIA_CACHE_LOCK:
        if source_namespace is None and media_id is None:
            _MEDIA_METADATA_CACHE.clear()
            return
        to_drop = [
            k
            for k in _MEDIA_METADATA_CACHE
            if (source_namespace is None or k[1] == source_namespace)
            and (media_id is None or k[2] == media_id)
        ]
        for k in to_drop:
            _MEDIA_METADATA_CACHE.pop(k, None)


def build_media_etag(sha256_hex: str | None, variant: str) -> str:
    digest = (sha256_hex or "static")[:24]
    return f'"{digest}-{variant}"'


def check_etag_not_modified(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    raw = if_none_match.strip()
    if raw == "*":
        return True
    candidates = [part.strip() for part in raw.split(",") if part.strip()]
    norm_etag = etag[2:] if etag.startswith("W/") else etag
    for cand in candidates:
        norm_cand = cand[2:] if cand.startswith("W/") else cand
        if norm_cand == norm_etag:
            return True
    return False
