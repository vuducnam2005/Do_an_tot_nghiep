"""Server-side validated attachment storage, EXIF stripping, thumbnail generation, and orphan cleanup."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
from pathlib import Path
import re
import secrets
import zipfile

from fastapi import status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.messaging.models import MsgAttachment, MsgConversation
from app.modules.messaging.schemas import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    AttachmentFileKind,
    MAX_ATTACHMENT_BYTES,
)

# Guard against decompression bombs (~25MP max decoded pixels)
Image.MAX_IMAGE_PIXELS = 25_000_000
MAX_THUMBNAIL_DIM = 480
MAX_ZIP_ENTRIES = 500
MAX_ZIP_UNCOMPRESSED_BYTES = 40 * 1024 * 1024

_FORBIDDEN_TEXT_PATTERNS = (
    re.compile(rb"<\s*script\b", re.IGNORECASE),
    re.compile(rb"<\s*svg\b", re.IGNORECASE),
    re.compile(rb"<\s*html\b", re.IGNORECASE),
    re.compile(rb"<!\s*doctype\s+html", re.IGNORECASE),
)

_SAFE_NAME_CHAR_RE = re.compile(r"[^\w.\-\u00C0-\u1EF9 ()\[\]]+", re.UNICODE)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def sanitize_display_filename(raw_name: str | None) -> str:
    """Keep readable original filename for UI while stripping path separators and control characters."""
    if not raw_name:
        return "tep-dinh-kem"
    base = Path(raw_name.replace("\\", "/")).name
    base = "".join(ch for ch in base if ord(ch) >= 32 and ch != "\x7f")
    base = _SAFE_NAME_CHAR_RE.sub("_", base).strip(" .")
    if not base:
        return "tep-dinh-kem"
    return base[:180]


def get_messaging_storage_root(settings: Settings) -> Path:
    root = settings.messaging_storage_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_safe_storage_path(settings: Settings, relpath: str) -> Path:
    """Strictly reject path traversal outside messaging_storage_dir."""
    if not relpath or relpath.startswith("/") or relpath.startswith("\\") or ".." in Path(relpath).parts:
        raise AppServiceError(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_ATTACHMENT_PATH",
            message="Đường dẫn tệp không hợp lệ.",
        )
    root = get_messaging_storage_root(settings)
    resolved = (root / relpath).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise AppServiceError(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_ATTACHMENT_PATH",
            message="Đường dẫn tệp vượt ngoài thư mục lưu trữ nội bộ.",
        ) from None
    return resolved


def _inspect_office_zip(raw_bytes: bytes) -> tuple[str, AttachmentFileKind, str] | None:
    """Safely verify XLSX or DOCX structure via ZIP inspection with zip-bomb caps."""
    try:
        with zipfile.ZipFile(BytesIO(raw_bytes)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise AppServiceError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="ATTACHMENT_UNSAFE_ARCHIVE",
                    message="Tệp nén tài liệu vượt quá giới hạn cấu trúc an toàn.",
                )
            total_uncompressed = sum(info.file_size for info in infos)
            if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise AppServiceError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="ATTACHMENT_UNSAFE_ARCHIVE",
                    message="Dung lượng giải nén của tài liệu vượt quá giới hạn an toàn.",
                )
            names = {info.filename for info in infos}
            if "xl/workbook.xml" in names and "[Content_Types].xml" in names:
                return (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "SPREADSHEET",
                    ".xlsx",
                )
            if "word/document.xml" in names and "[Content_Types].xml" in names:
                return (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "DOCUMENT",
                    ".docx",
                )
            return None
    except AppServiceError:
        raise
    except Exception:
        return None


def _sniff_and_process_upload(
    raw_bytes: bytes,
    original_filename: str,
) -> tuple[bytes, bytes | None, str, AttachmentFileKind, str, int | None, int | None]:
    """
    Validate file solely by server-side magic bytes / real parser decode (never trusting client Content-Type).
    Returns: (clean_bytes, thumb_bytes, detected_mime, file_kind, safe_ext, width, height).
    """
    if not raw_bytes:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="EMPTY_ATTACHMENT",
            message="Tệp tải lên đang trống.",
        )
    if len(raw_bytes) > MAX_ATTACHMENT_BYTES:
        raise AppServiceError(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code="ATTACHMENT_TOO_LARGE",
            message="Dung lượng mỗi tệp không được vượt quá 10 MB.",
        )

    ext_lower = Path(original_filename).suffix.lower()
    if ext_lower and ext_lower not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise AppServiceError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_ATTACHMENT_TYPE",
            message="Chỉ hỗ trợ ảnh (JPG, PNG, WebP) và tài liệu (PDF, XLSX, CSV, DOCX).",
        )

    # Reject active web formats explicitly even if renamed
    head_sample = raw_bytes[:2048]
    if b"<svg" in head_sample.lower() or b"<html" in head_sample.lower() or b"<script" in head_sample.lower():
        raise AppServiceError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="FORBIDDEN_ACTIVE_CONTENT",
            message="Không cho phép tải lên tệp HTML, SVG hoặc mã thực thi.",
        )

    # 1) Images: JPEG / PNG / WebP — decode via Pillow, enforce pixel cap, strip EXIF, generate thumbnail
    is_jpeg = raw_bytes.startswith(b"\xff\xd8\xff")
    is_png = raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    if is_jpeg or is_png or is_webp:
        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                img_format = (img.format or "").upper()
                if img_format not in ("JPEG", "PNG", "WEBP"):
                    raise AppServiceError(
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        error_code="UNSUPPORTED_IMAGE_FORMAT",
                        message="Chỉ hỗ trợ định dạng ảnh JPG, PNG hoặc WebP hợp lệ.",
                    )
                img.verify()
            # Re-open to decode pixels cleanly after verify() and strip EXIF/metadata
            with Image.open(BytesIO(raw_bytes)) as decoded:
                normalized = ImageOps.exif_transpose(decoded)
                width, height = normalized.size
                if width <= 0 or height <= 0 or (width * height) > 25_000_000:
                    raise AppServiceError(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        error_code="IMAGE_DIMENSIONS_EXCEEDED",
                        message="Kích thước ảnh vượt quá giới hạn an toàn (tối đa 25 triệu điểm ảnh).",
                    )
                out_buf = BytesIO()
                if img_format == "JPEG":
                    clean_img = normalized.convert("RGB")
                    clean_img.save(out_buf, format="JPEG", quality=88, optimize=True)
                    mime, safe_ext = "image/jpeg", ".jpg"
                elif img_format == "PNG":
                    clean_img = normalized.convert("RGBA") if normalized.mode in ("RGBA", "LA", "P") else normalized.convert("RGB")
                    clean_img.save(out_buf, format="PNG", optimize=True)
                    mime, safe_ext = "image/png", ".png"
                else:
                    clean_img = normalized.convert("RGBA") if normalized.mode in ("RGBA", "LA", "P") else normalized.convert("RGB")
                    clean_img.save(out_buf, format="WEBP", quality=86)
                    mime, safe_ext = "image/webp", ".webp"
                clean_bytes = out_buf.getvalue()

                thumb_img = clean_img.copy()
                thumb_img.thumbnail((MAX_THUMBNAIL_DIM, MAX_THUMBNAIL_DIM))
                thumb_buf = BytesIO()
                thumb_img.convert("RGB").save(thumb_buf, format="JPEG", quality=80, optimize=True)
                return clean_bytes, thumb_buf.getvalue(), mime, "IMAGE", safe_ext, width, height
        except AppServiceError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="IMAGE_DECOMPRESSION_BOMB",
                message="Ảnh có độ phân giải quá lớn vượt ngưỡng giải mã an toàn.",
            ) from None
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="CORRUPT_IMAGE",
                message="Tệp ảnh bị lỗi hoặc không đúng định dạng JPG/PNG/WebP.",
            ) from None

    # 2) PDF
    if raw_bytes.startswith(b"%PDF-"):
        return raw_bytes, None, "application/pdf", "PDF", ".pdf", None, None

    # 3) Office OpenXML (XLSX / DOCX)
    if raw_bytes.startswith(b"PK\x03\x04"):
        office = _inspect_office_zip(raw_bytes)
        if office is not None:
            mime, kind, safe_ext = office
            return raw_bytes, None, mime, kind, safe_ext, None, None
        raise AppServiceError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_ZIP_ARCHIVE",
            message="Chỉ hỗ trợ tệp bảng tính XLSX hoặc tài liệu DOCX hợp lệ.",
        )

    # 4) CSV (must have .csv extension and valid UTF-8 text without binary NUL or HTML/SVG tags)
    if ext_lower == ".csv":
        if b"\x00" in raw_bytes:
            raise AppServiceError(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                error_code="INVALID_CSV_BINARY",
                message="Tệp CSV chứa dữ liệu nhị phân không hợp lệ.",
            )
        for pat in _FORBIDDEN_TEXT_PATTERNS:
            if pat.search(raw_bytes):
                raise AppServiceError(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    error_code="FORBIDDEN_ACTIVE_CONTENT",
                    message="Tệp CSV chứa thẻ mã nguồn không được phép.",
                )
        try:
            raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="INVALID_CSV_ENCODING",
                message="Tệp CSV cần được mã hóa UTF-8 hợp lệ.",
            ) from None
        return raw_bytes, None, "text/csv; charset=utf-8", "SPREADSHEET", ".csv", None, None

    raise AppServiceError(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        error_code="UNSUPPORTED_ATTACHMENT_TYPE",
        message="Định dạng tệp không được hỗ trợ. Chỉ chấp nhận JPG, PNG, WebP, PDF, XLSX, CSV, DOCX.",
    )


def store_validated_attachment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation: MsgConversation,
    original_filename: str,
    raw_bytes: bytes,
) -> MsgAttachment:
    """Validate upload bytes, write safely to internal storage, and persist STAGED MsgAttachment row."""
    clean_name = sanitize_display_filename(original_filename)
    clean_bytes, thumb_bytes, detected_mime, file_kind, safe_ext, width, height = (
        _sniff_and_process_upload(raw_bytes, clean_name)
    )
    now = _utc_now()
    public_id = f"matt_{secrets.token_hex(10)}"
    rel_dir = Path(now.strftime("%Y")) / now.strftime("%m")
    storage_relpath = (rel_dir / f"{public_id}{safe_ext}").as_posix()
    thumb_relpath = (rel_dir / f"{public_id}_thumb.jpg").as_posix() if thumb_bytes else None

    target_path = resolve_safe_storage_path(settings, storage_relpath)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(clean_bytes)

    if thumb_bytes and thumb_relpath:
        thumb_path = resolve_safe_storage_path(settings, thumb_relpath)
        thumb_path.write_bytes(thumb_bytes)

    row = MsgAttachment(
        public_id=public_id,
        source_namespace=conversation.source_namespace,
        uploaded_by_user_id=current_user.id,
        conversation_id=conversation.id,
        message_id=None,
        original_filename=clean_name,
        storage_relpath=storage_relpath,
        thumbnail_relpath=thumb_relpath,
        detected_mime=detected_mime,
        file_kind=file_kind,
        size_bytes=len(clean_bytes),
        sha256_hex=hashlib.sha256(clean_bytes).hexdigest(),
        image_width=width,
        image_height=height,
        status="STAGED",
        created_at=now,
    )
    session.add(row)
    session.flush()
    return row


def cleanup_orphaned_attachments(
    session: Session,
    *,
    settings: Settings,
    max_age_minutes: int = 120,
) -> int:
    """Remove unattached STAGED files older than max_age_minutes without ever touching attached files."""
    cutoff = _utc_now() - timedelta(minutes=max(1, max_age_minutes))
    stale_rows = list(
        session.scalars(
            select(MsgAttachment)
            .where(
                MsgAttachment.status == "STAGED",
                MsgAttachment.message_id.is_(None),
                MsgAttachment.created_at < cutoff,
            )
            .limit(100)
        )
    )
    removed = 0
    for row in stale_rows:
        try:
            p = resolve_safe_storage_path(settings, row.storage_relpath)
            if p.is_file():
                p.unlink(missing_ok=True)
            if row.thumbnail_relpath:
                tp = resolve_safe_storage_path(settings, row.thumbnail_relpath)
                if tp.is_file():
                    tp.unlink(missing_ok=True)
        except Exception:
            # Never fail request on best-effort file unlink
            pass
        row.status = "ORPHANED_DELETED"
        removed += 1
    if removed:
        session.flush()
    return removed
