"""Server-side validated user avatar upload, EXIF stripping, safe storage, and authenticated retrieval."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from io import BytesIO
from pathlib import Path
import secrets

from fastapi import status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import inspect as sa_inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, IdentityNotFoundError, UserNotFoundError
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.identity.models import IdentityUserAvatar
from app.modules.identity.schemas import IdentityUserProfilePublic

# Guard against decompression bombs (~25MP max decoded pixels)
Image.MAX_IMAGE_PIXELS = 25_000_000

MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB
AVATAR_MAX_DIM = 256
ALLOWED_AVATAR_MIMES: frozenset[str] = frozenset({"image/jpeg", "image/png", "image/webp"})
_FORBIDDEN_HEAD_TOKENS = (b"<svg", b"<html", b"<script", b"<!doctype")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def has_user_avatars_table(session: Session) -> bool:
    """Safely detect identity_user_avatars table so pre-0053 downgrade schemas stay compatible."""
    bind = session.get_bind()
    if bind is None:
        return False
    cur_schema = session.execute(text("SELECT current_schema()")).scalar()
    inspector = sa_inspect(session.connection())
    return bool(inspector.has_table("identity_user_avatars", schema=cur_schema))


def build_avatar_url(avatar_version: str | None) -> str | None:
    """Return authenticated same-origin BFF URL with cache-busting version token."""
    cleaned = (avatar_version or "").strip()
    if not cleaned:
        return None
    return f"/api/v1/identity/me/avatar?v={cleaned}"


def load_user_avatar_url(session: Session, user_id: int) -> str | None:
    """Resolve authenticated avatar URL for one user without failing on pre-0053 schemas."""
    if not has_user_avatars_table(session):
        return None
    version = session.scalar(
        select(IdentityUserAvatar.avatar_version).where(IdentityUserAvatar.user_id == int(user_id))
    )
    return build_avatar_url(version)


def get_avatar_storage_root(settings: Settings) -> Path:
    root = settings.avatar_storage_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_safe_avatar_path(settings: Settings, relpath: str) -> Path:
    """Strictly prevent path traversal outside avatar_storage_dir."""
    if not relpath or relpath.startswith("/") or relpath.startswith("\\") or ".." in Path(relpath).parts:
        raise AppServiceError(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_AVATAR_PATH",
            message="Đường dẫn ảnh đại diện không hợp lệ.",
        )
    root = get_avatar_storage_root(settings)
    resolved = (root / relpath).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise AppServiceError(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_AVATAR_PATH",
            message="Đường dẫn ảnh đại diện vượt ngoài phạm vi lưu trữ nội bộ.",
        ) from None
    return resolved


def process_avatar_bytes(raw_bytes: bytes) -> tuple[bytes, str, str, int, int, str]:
    """
    Validate avatar strictly by server-side magic bytes + Pillow decode, strip EXIF/metadata,
    square-crop & resize to <=256px, and re-encode cleanly to WebP.
    Returns: (clean_bytes, mime_type, safe_ext, width, height, sha256_hex).
    """
    if not raw_bytes:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="EMPTY_AVATAR",
            message="Vui lòng chọn tệp ảnh hợp lệ để tải lên.",
        )
    if len(raw_bytes) > MAX_AVATAR_BYTES:
        raise AppServiceError(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code="AVATAR_TOO_LARGE",
            message="Dung lượng ảnh đại diện không được vượt quá 2 MB.",
        )

    head_lower = raw_bytes[:2048].lower()
    if any(tok in head_lower for tok in _FORBIDDEN_HEAD_TOKENS):
        raise AppServiceError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="FORBIDDEN_ACTIVE_CONTENT",
            message="Không cho phép tải lên tệp SVG, HTML hoặc mã thực thi.",
        )

    is_jpeg = raw_bytes.startswith(b"\xff\xd8\xff")
    is_png = raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        raise AppServiceError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_AVATAR_TYPE",
            message="Ảnh đại diện chỉ hỗ trợ định dạng JPG, PNG hoặc WebP.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in ("JPEG", "PNG", "WEBP"):
                raise AppServiceError(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    error_code="UNSUPPORTED_AVATAR_TYPE",
                    message="Ảnh đại diện chỉ hỗ trợ định dạng JPG, PNG hoặc WebP hợp lệ.",
                )
            img.verify()

        with Image.open(BytesIO(raw_bytes)) as decoded:
            normalized = ImageOps.exif_transpose(decoded)
            orig_w, orig_h = normalized.size
            if orig_w <= 0 or orig_h <= 0 or (orig_w * orig_h) > 25_000_000:
                raise AppServiceError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="IMAGE_DIMENSIONS_EXCEEDED",
                    message="Kích thước ảnh vượt quá giới hạn an toàn.",
                )

            target_edge = min(AVATAR_MAX_DIM, max(orig_w, orig_h))
            square = ImageOps.fit(
                normalized,
                (target_edge, target_edge),
                method=Image.Resampling.LANCZOS,
            )
            converted = (
                square.convert("RGBA")
                if square.mode in ("RGBA", "LA", "P")
                else square.convert("RGB")
            )
            out_buf = BytesIO()
            converted.save(out_buf, format="WEBP", quality=86, method=4)
            clean_bytes = out_buf.getvalue()
            width, height = converted.size
            sha256_hex = hashlib.sha256(clean_bytes).hexdigest()
            return clean_bytes, "image/webp", ".webp", width, height, sha256_hex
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
            message="Tệp ảnh bị lỗi hoặc không đúng định dạng JPG, PNG, WebP.",
        ) from None


def _unlink_silent(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def upload_own_avatar(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_bytes: bytes,
) -> IdentityUserProfilePublic:
    """Validate and store a new profile avatar strictly for the authenticated user."""
    from app.modules.identity.service import _to_profile_public, get_or_create_user_profile

    user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    if user is None or not user.is_active:
        raise UserNotFoundError()

    if not has_user_avatars_table(session):
        raise AppServiceError(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AVATAR_STORAGE_NOT_READY",
            message="Chức năng ảnh đại diện chưa sẵn sàng trên cơ sở dữ liệu hiện tại.",
        )

    clean_bytes, mime_type, safe_ext, width, height, sha256_hex = process_avatar_bytes(raw_bytes)
    avatar_version = f"avt_{secrets.token_hex(8)}"
    relpath = f"u_{user.id}/{avatar_version}{safe_ext}"
    dest_path = resolve_safe_avatar_path(settings, relpath)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(f"{safe_ext}.tmp")

    now = _utc_now()
    old_path: Path | None = None
    try:
        tmp_path.write_bytes(clean_bytes)
        tmp_path.replace(dest_path)

        prof = get_or_create_user_profile(session, user)
        existing = session.scalar(
            select(IdentityUserAvatar).where(IdentityUserAvatar.user_id == user.id)
        )
        if existing is not None:
            try:
                old_path = resolve_safe_avatar_path(settings, existing.storage_relpath)
            except AppServiceError:
                old_path = None
            existing.avatar_version = avatar_version
            existing.storage_relpath = relpath
            existing.mime_type = mime_type
            existing.size_bytes = len(clean_bytes)
            existing.width = width
            existing.height = height
            existing.sha256_hex = sha256_hex
            existing.updated_at = now
        else:
            session.add(
                IdentityUserAvatar(
                    user_id=user.id,
                    avatar_version=avatar_version,
                    storage_relpath=relpath,
                    mime_type=mime_type,
                    size_bytes=len(clean_bytes),
                    width=width,
                    height=height,
                    sha256_hex=sha256_hex,
                    updated_at=now,
                )
            )

        prof.self_updated_at = now
        prof.updated_at = now

        auth_ns = settings.sales_default_namespace.strip() or "default_retail"
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="SELF_AVATAR_UPDATED",
            severity="INFO",
            actor_user_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            target_type="AUTH_USER",
            target_id=user.username,
            outcome="SUCCEEDED",
            summary_vi=f"Người dùng {user.username} cập nhật ảnh đại diện cá nhân.",
            details={"mime_type": mime_type, "size_bytes": len(clean_bytes)},
            now=now,
        )
        session.commit()
    except Exception:
        session.rollback()
        _unlink_silent(tmp_path)
        _unlink_silent(dest_path)
        raise

    if old_path is not None and old_path != dest_path:
        _unlink_silent(old_path)

    session.refresh(user)
    session.refresh(prof)
    return _to_profile_public(user, prof, avatar_url=build_avatar_url(avatar_version))


def delete_own_avatar(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> IdentityUserProfilePublic:
    """Remove the authenticated user's profile avatar cleanly."""
    from app.modules.identity.service import _to_profile_public, get_or_create_user_profile

    user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    if user is None or not user.is_active:
        raise UserNotFoundError()

    prof = get_or_create_user_profile(session, user)
    if not has_user_avatars_table(session):
        return _to_profile_public(user, prof, avatar_url=None)

    existing = session.scalar(
        select(IdentityUserAvatar).where(IdentityUserAvatar.user_id == user.id)
    )
    old_path: Path | None = None
    now = _utc_now()
    if existing is not None:
        try:
            old_path = resolve_safe_avatar_path(settings, existing.storage_relpath)
        except AppServiceError:
            old_path = None
        session.delete(existing)
        prof.self_updated_at = now
        prof.updated_at = now
        auth_ns = settings.sales_default_namespace.strip() or "default_retail"
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="SELF_AVATAR_REMOVED",
            severity="INFO",
            actor_user_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            target_type="AUTH_USER",
            target_id=user.username,
            outcome="SUCCEEDED",
            summary_vi=f"Người dùng {user.username} gỡ ảnh đại diện cá nhân.",
            now=now,
        )
        session.commit()
        _unlink_silent(old_path)
        session.refresh(prof)

    return _to_profile_public(user, prof, avatar_url=None)


def read_own_avatar(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> tuple[bytes, str]:
    """Read raw validated image bytes strictly for current_user.id."""
    if not has_user_avatars_table(session):
        raise IdentityNotFoundError("Tài khoản chưa có ảnh đại diện.")
    row = session.scalar(
        select(IdentityUserAvatar).where(IdentityUserAvatar.user_id == current_user.id)
    )
    if row is None or row.mime_type not in ALLOWED_AVATAR_MIMES:
        raise IdentityNotFoundError("Tài khoản chưa có ảnh đại diện.")
    file_path = resolve_safe_avatar_path(settings, row.storage_relpath)
    if not file_path.is_file():
        raise IdentityNotFoundError("Tệp ảnh đại diện không tồn tại trên hệ thống.")
    return file_path.read_bytes(), row.mime_type
