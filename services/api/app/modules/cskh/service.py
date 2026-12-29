"""Core service logic for isolated Public Customer Support (CSKH).

Security invariants:
- Completely isolated from internal msg_* tables/threads.
- Customer queries filter visibility == 'PUBLIC_THREAD' at SQL layer (zero STAFF_INTERNAL_NOTE leak).
- Customer contact dossier (phone, email, address, order history) is returned STRICTLY on staff endpoints after branch access check.
- Staff branch managers only see conversations currently assigned to their branches (unassigned NULL queue requires cskh:manage_all).
- Reassigning a conversation writes an immutable audit row and revokes old branch REST/download/SSE access instantly.
- Attachments validate magic bytes, strip image EXIF via Pillow, block SVG/HTML/executables, and live under settings.cskh_storage_dir.
- STAGED unattached draft uploads are isolated strictly to the uploading principal and bounded in count & lifetime.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
from typing import Any

from PIL import Image, ImageOps
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.ai.rate_limiter import get_ai_rate_limiter
from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import (
    CommerceOrder,
    StorefrontCustomerAccount,
    StorefrontCustomerAddress,
)
from app.modules.cskh.models import (
    CskhAssignmentAudit,
    CskhAttachment,
    CskhConversation,
    CskhMessage,
)
from app.modules.cskh.realtime import notify_cskh_subscribers, record_cskh_event_in_tx
from app.modules.cskh.schemas import (
    CskhAttachmentPublic,
    CskhConversationDetail,
    CskhConversationSummary,
    CskhCustomerContactDossier,
    CskhMessagePublic,
    CskhOrderCardSummary,
    CskhSendMessageRequest,
    CustomerCreateTicketRequest,
    CustomerSupportPrefillOrder,
    CustomerSupportPrefillResponse,
    StaffAssignTicketRequest,
    StaffUpdateTicketStatusRequest,
)
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

Image.MAX_IMAGE_PIXELS = 25_000_000
MAX_CSKH_ATTACHMENT_BYTES = 5 * 1024 * 1024
MAX_STAGED_UNATTACHED_PER_UPLOADER = 15
STAGED_ATTACHMENT_TTL = timedelta(hours=24)

_ALLOWED_IMG = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}
_SAFE_FILENAME_RE = re.compile(r"[^\w.\-\u00C0-\u1EF9 ]+", re.UNICODE)
_VN_MOBILE_PHONE_RE = re.compile(r"^0[35789]\d{8}$")

PREFERRED_CONTACT_LABELS_VI: dict[str, str] = {
    "WEB_AND_PHONE": "Phản hồi trên web & Gọi điện",
    "PHONE_CALL": "Ưu tiên Gọi điện trực tiếp",
    "ZALO_MESSAGE": "Ưu tiên nhắn Zalo theo SĐT",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_filename(name: str | None) -> str:
    base = Path((name or "tep-minh-chung").replace("\\", "/")).name
    base = _SAFE_FILENAME_RE.sub("_", base).strip(" .")
    return (base or "tep-minh-chung")[:160]


def normalize_and_validate_vn_phone(raw: str | None) -> str | None:
    """Validate and normalize Vietnamese mobile phone numbers (0[35789]xxxxxxxx or +84...)."""
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    compact = re.sub(r"[\s.\-()]+", "", stripped)
    if compact.startswith("+84"):
        compact = "0" + compact[3:]
    elif compact.startswith("84") and len(compact) == 11:
        compact = "0" + compact[2:]
    if not _VN_MOBILE_PHONE_RE.match(compact):
        raise AppServiceError(
            422,
            "INVALID_CONTACT_PHONE",
            "Số điện thoại liên hệ không hợp lệ. Vui lòng nhập số di động Việt Nam 10 chữ số (ví dụ: 0912 345 678 hoặc +84912345678).",
        )
    return compact


def _extract_zalo_digits(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits:
        return None
    if digits.startswith("84") and len(digits) == 11:
        return "0" + digits[2:]
    return digits


def _format_address_summary(addr: StorefrontCustomerAddress) -> str | None:
    if addr.normalized_address and addr.normalized_address.strip():
        return addr.normalized_address.strip()
    parts = [
        p.strip()
        for p in (addr.street_address, addr.ward_name, addr.district_name, addr.city_name)
        if p and p.strip()
    ]
    return ", ".join(parts) if parts else None


def _extract_shipping_snapshot_contact(order: CommerceOrder | None) -> tuple[str | None, str | None]:
    """Return (recipient_phone, address_summary) from CommerceOrder.shipping_snapshot_json."""
    if order is None or not order.shipping_snapshot_json:
        return None, None
    try:
        snap = json.loads(order.shipping_snapshot_json)
    except Exception:
        return None, None
    if not isinstance(snap, dict):
        return None, None
    raw_phone = str(snap.get("recipient_phone") or "").strip() or None
    addr_text = str(snap.get("normalized_address") or snap.get("delivery_address") or "").strip()
    if not addr_text:
        parts = [
            str(snap.get(k) or "").strip()
            for k in ("street_address", "ward_name", "district_name", "city_name")
        ]
        addr_text = ", ".join(p for p in parts if p)
    return raw_phone, (addr_text or None)


def _can_staff_manage_all(user: AuthUserPublic) -> bool:
    return bool(
        (user.is_admin or "cskh:manage_all" in user.permissions)
        and getattr(user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
    )


def _resolve_cskh_root(settings: Settings) -> Path:
    root = settings.cskh_storage_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_safe_cskh_path(settings: Settings, relpath: str) -> Path:
    if not relpath or relpath.startswith(("/", "\\")) or ".." in Path(relpath).parts:
        raise AppServiceError(400, "INVALID_ATTACHMENT_PATH", "Đường dẫn tệp không hợp lệ.")
    root = _resolve_cskh_root(settings)
    target = (root / relpath).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise AppServiceError(400, "INVALID_ATTACHMENT_PATH", "Đường dẫn tệp vượt giới hạn thư mục.") from None
    return target


def _safe_unlink_attachment_files(settings: Settings, att: CskhAttachment) -> None:
    for rel in (att.storage_relpath, att.thumbnail_relpath):
        if not rel:
            continue
        try:
            path = resolve_safe_cskh_path(settings, rel)
            if path.is_file():
                path.unlink(missing_ok=True)
        except Exception:
            pass


def _cleanup_and_enforce_staged_quota(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    uploaded_by_type: str,
    uploaded_by_ref_id: str,
) -> None:
    cutoff = _now() - STAGED_ATTACHMENT_TTL
    expired = list(
        session.scalars(
            select(CskhAttachment).where(
                CskhAttachment.source_namespace == source_namespace,
                CskhAttachment.conversation_id.is_(None),
                CskhAttachment.uploaded_by_type == uploaded_by_type,
                CskhAttachment.uploaded_by_ref_id == uploaded_by_ref_id,
                CskhAttachment.status == "STAGED",
                CskhAttachment.created_at < cutoff,
            )
        ).all()
    )
    if expired:
        for att in expired:
            _safe_unlink_attachment_files(settings, att)
            att.status = "DELETED"
        session.flush()

    active_count = int(
        session.scalar(
            select(func.count(CskhAttachment.id)).where(
                CskhAttachment.source_namespace == source_namespace,
                CskhAttachment.conversation_id.is_(None),
                CskhAttachment.uploaded_by_type == uploaded_by_type,
                CskhAttachment.uploaded_by_ref_id == uploaded_by_ref_id,
                CskhAttachment.status == "STAGED",
            )
        )
        or 0
    )
    if active_count >= MAX_STAGED_UNATTACHED_PER_UPLOADER:
        raise AppServiceError(
            429,
            "TOO_MANY_STAGED_ATTACHMENTS",
            f"Bạn đang giữ tối đa {MAX_STAGED_UNATTACHED_PER_UPLOADER} tệp nháp chưa gửi. Vui lòng xóa bớt tệp cũ trước khi tải thêm.",
        )


def store_validated_cskh_attachment(
    session: Session,
    *,
    settings: Settings,
    conversation: CskhConversation | None,
    source_namespace: str | None = None,
    uploaded_by_type: str,
    uploaded_by_ref_id: str,
    visibility: str,
    original_filename: str | None,
    raw_bytes: bytes,
) -> CskhAttachmentPublic:
    ns = conversation.source_namespace if conversation is not None else (source_namespace or "").strip()
    if not ns:
        raise AppServiceError(400, "MISSING_NAMESPACE", "Thiếu phạm vi lưu trữ tệp đính kèm.")

    if not raw_bytes or len(raw_bytes) > MAX_CSKH_ATTACHMENT_BYTES:
        raise AppServiceError(413, "ATTACHMENT_TOO_LARGE", "Tệp đính kèm CSKH phải nhỏ hơn hoặc bằng 5 MB.")
    head = raw_bytes.lstrip()[:256].lower()
    if head.startswith((b"<svg", b"<?xml", b"<!doctype", b"<html", b"mz", b"\x7felf")):
        raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ chấp nhận ảnh JPG, PNG, WebP hoặc tài liệu PDF.")

    if conversation is None:
        _cleanup_and_enforce_staged_quota(
            session,
            settings=settings,
            source_namespace=ns,
            uploaded_by_type=uploaded_by_type,
            uploaded_by_ref_id=uploaded_by_ref_id,
        )

    root = _resolve_cskh_root(settings)
    sub = root / "attachments"
    sub.mkdir(parents=True, exist_ok=True)
    stem = secrets.token_hex(12)
    thumb_rel: str | None = None

    if raw_bytes.startswith(b"%PDF-"):
        mime = "application/pdf"
        main_rel = f"attachments/{stem}.pdf"
        out_bytes = raw_bytes
    else:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                fmt = (probe.format or "").upper()
                if fmt not in _ALLOWED_IMG:
                    raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ chấp nhận ảnh JPG, PNG, WebP hoặc PDF.")
                probe.verify()
            with Image.open(io.BytesIO(raw_bytes)) as img:
                w, h = img.size
                if w <= 0 or h <= 0 or w * h > 25_000_000:
                    raise AppServiceError(415, "IMAGE_DIMENSIONS_UNSAFE", "Kích thước ảnh vượt giới hạn an toàn.")
                clean = ImageOps.exif_transpose(img).convert("RGBA" if fmt == "PNG" else "RGB")
                buf = io.BytesIO()
                clean.save(buf, format="WEBP", quality=84, method=4)
                out_bytes = buf.getvalue()
                mime = "image/webp"
                main_rel = f"attachments/{stem}.webp"

                thumb = clean.copy()
                thumb.thumbnail((420, 420))
                tbuf = io.BytesIO()
                thumb.save(tbuf, format="WEBP", quality=78, method=4)
                thumb_rel = f"attachments/{stem}_thumb.webp"
                (root / thumb_rel).write_bytes(tbuf.getvalue())
        except AppServiceError:
            raise
        except Exception:
            raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Tệp không hợp lệ hoặc bị hỏng.") from None

    (root / main_rel).write_bytes(out_bytes)
    att = CskhAttachment(
        public_id=f"catt_{secrets.token_hex(10)}",
        source_namespace=ns,
        conversation_id=conversation.id if conversation is not None else None,
        message_id=None,
        visibility=visibility,
        uploaded_by_type=uploaded_by_type,
        uploaded_by_ref_id=uploaded_by_ref_id,
        original_filename=_sanitize_filename(original_filename),
        storage_relpath=main_rel,
        thumbnail_relpath=thumb_rel,
        detected_mime=mime,
        size_bytes=len(out_bytes),
        sha256_hex=hashlib.sha256(out_bytes).hexdigest(),
        status="STAGED",
        created_at=_now(),
    )
    session.add(att)
    session.commit()
    return CskhAttachmentPublic(
        attachment_id=att.public_id,
        original_filename=att.original_filename,
        detected_mime=att.detected_mime,
        size_bytes=int(att.size_bytes),
        has_thumbnail=bool(att.thumbnail_relpath),
        visibility=att.visibility,  # type: ignore[arg-type]
        created_at=att.created_at,
    )


def delete_staged_cskh_attachment(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    attachment_id: str,
    uploaded_by_type: str,
    uploaded_by_ref_id: str,
    staff_user: AuthUserPublic | None = None,
) -> dict[str, Any]:
    att = session.scalar(
        select(CskhAttachment).where(
            CskhAttachment.public_id == attachment_id,
            CskhAttachment.source_namespace == source_namespace,
            CskhAttachment.uploaded_by_type == uploaded_by_type,
            CskhAttachment.uploaded_by_ref_id == uploaded_by_ref_id,
            CskhAttachment.status == "STAGED",
        )
    )
    if att is None:
        raise AppServiceError(404, "ATTACHMENT_NOT_FOUND", "Không tìm thấy tệp nháp có thể gỡ bỏ.")
    if staff_user is not None and att.conversation_id is not None:
        conv = session.get(CskhConversation, att.conversation_id)
        if conv is not None:
            _assert_staff_conversation_access(session, ns=source_namespace, user=staff_user, conversation=conv)
    _safe_unlink_attachment_files(settings, att)
    att.status = "DELETED"
    session.commit()
    return {"deleted": True, "attachment_id": attachment_id}


def _assert_staff_conversation_access(
    session: Session,
    *,
    ns: str,
    user: AuthUserPublic,
    conversation: CskhConversation,
) -> None:
    if _can_staff_manage_all(user):
        return
    if conversation.location_id is None:
        raise LocationAccessDeniedError("Hội thoại chưa phân chi nhánh chỉ dành cho quản trị CSKH toàn chuỗi.")
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
    if conversation.location_id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError("Bạn không có quyền truy cập hội thoại CSKH của chi nhánh khác.")


def _build_order_card_from_order(session: Session, order: CommerceOrder) -> CskhOrderCardSummary:
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    return CskhOrderCardSummary(
        order_id=order.public_id,
        order_code=order.order_code,
        location_name=loc.location_name if loc else "Chi nhánh xử lý",
        order_status=order.order_status,
        payment_status=order.payment_status,
        fulfillment_status=order.fulfillment_status,
        total_payable_vnd=int(order.total_payable_vnd),
    )


def _build_order_card(session: Session, *, order_public_id: str | None) -> CskhOrderCardSummary | None:
    if not order_public_id:
        return None
    order = session.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_public_id))
    if order is None:
        return None
    return _build_order_card_from_order(session, order)


def _resolve_customer_suggested_phone_and_address(
    session: Session,
    *,
    source_namespace: str,
    account: StorefrontCustomerAccount | None,
    linked_order: CommerceOrder | None = None,
    ticket_contact_phone: str | None = None,
) -> tuple[str | None, str | None, str | None]:
    """Return (primary_phone, phone_source_label_vi, default_address_summary)."""
    default_addr: StorefrontCustomerAddress | None = None
    latest_order: CommerceOrder | None = None
    if account is not None:
        default_addr = session.scalar(
            select(StorefrontCustomerAddress)
            .where(
                StorefrontCustomerAddress.source_namespace == source_namespace,
                StorefrontCustomerAddress.customer_account_id == account.id,
            )
            .order_by(desc(StorefrontCustomerAddress.is_default), desc(StorefrontCustomerAddress.updated_at))
            .limit(1)
        )
        latest_order = session.scalar(
            select(CommerceOrder)
            .where(
                CommerceOrder.source_namespace == source_namespace,
                CommerceOrder.customer_account_id == account.id,
            )
            .order_by(desc(CommerceOrder.created_at))
            .limit(1)
        )

    linked_phone, linked_addr = _extract_shipping_snapshot_contact(linked_order)
    latest_phone, latest_addr = _extract_shipping_snapshot_contact(latest_order)
    saved_addr_phone = (
        default_addr.recipient_phone.strip()
        if default_addr is not None and default_addr.recipient_phone and default_addr.recipient_phone.strip()
        else None
    )
    saved_addr_summary = _format_address_summary(default_addr) if default_addr is not None else None
    account_phone = (
        account.phone_normalized.strip()
        if account is not None and account.phone_normalized and account.phone_normalized.strip()
        else None
    )
    ticket_phone = ticket_contact_phone.strip() if ticket_contact_phone and ticket_contact_phone.strip() else None

    primary_phone: str | None = None
    source_label_vi: str | None = None
    if ticket_phone:
        primary_phone = ticket_phone
        source_label_vi = "SĐT khách ghi trên phiếu hỗ trợ"
    elif account_phone:
        primary_phone = account_phone
        source_label_vi = "SĐT tài khoản thành viên"
    elif linked_phone:
        primary_phone = linked_phone
        source_label_vi = "SĐT nhận hàng trên đơn liên quan"
    elif saved_addr_phone:
        primary_phone = saved_addr_phone
        source_label_vi = "SĐT trong sổ địa chỉ giao hàng"
    elif latest_phone:
        primary_phone = latest_phone
        source_label_vi = "SĐT nhận hàng đơn gần nhất"

    address_summary = saved_addr_summary or linked_addr or latest_addr
    return primary_phone, source_label_vi, address_summary


def _build_customer_contact_dossier(
    session: Session,
    *,
    conv: CskhConversation,
    cust: StorefrontCustomerAccount | None,
    linked_order: CommerceOrder | None,
) -> CskhCustomerContactDossier | None:
    if cust is None:
        return None
    primary_phone, phone_source_label_vi, address_summary = _resolve_customer_suggested_phone_and_address(
        session,
        source_namespace=conv.source_namespace,
        account=cust,
        linked_order=linked_order,
        ticket_contact_phone=conv.contact_phone,
    )
    orders = list(
        session.scalars(
            select(CommerceOrder)
            .where(
                CommerceOrder.source_namespace == conv.source_namespace,
                CommerceOrder.customer_account_id == cust.id,
            )
            .order_by(desc(CommerceOrder.created_at))
        ).all()
    )
    total_orders = len(orders)
    completed_orders = sum(1 for o in orders if o.order_status == "COMPLETED")
    total_spent = sum(
        max(0, int(o.total_payable_vnd) - int(o.refunded_amount_vnd or 0))
        for o in orders
        if o.payment_status == "PAID" or o.order_status == "COMPLETED"
    )
    recent_cards = [_build_order_card_from_order(session, o) for o in orders[:3]]
    pref_method = conv.preferred_contact_method or "WEB_AND_PHONE"
    return CskhCustomerContactDossier(
        customer_public_id=cust.public_id,
        full_name=cust.full_name,
        primary_phone=primary_phone,
        primary_phone_zalo_digits=_extract_zalo_digits(primary_phone),
        phone_source_label_vi=phone_source_label_vi,
        ticket_contact_phone=conv.contact_phone,
        account_phone=cust.phone_normalized,
        email=cust.email_normalized,
        preferred_contact_method=pref_method,  # type: ignore[arg-type]
        preferred_contact_label_vi=PREFERRED_CONTACT_LABELS_VI.get(
            pref_method, PREFERRED_CONTACT_LABELS_VI["WEB_AND_PHONE"]
        ),
        default_address_summary=address_summary,
        member_since=cust.created_at,
        total_orders_count=total_orders,
        completed_orders_count=completed_orders,
        total_spent_vnd=int(total_spent),
        recent_orders=recent_cards,
    )


def _conversation_has_attachments(session: Session, *, conv_id: int, for_staff: bool) -> bool:
    stmt = select(CskhAttachment.id).where(
        CskhAttachment.conversation_id == conv_id,
        CskhAttachment.status == "ATTACHED",
    )
    if not for_staff:
        stmt = stmt.where(CskhAttachment.visibility == "PUBLIC_THREAD")
    return session.scalar(stmt.limit(1)) is not None


def _serialize_summary(
    session: Session,
    *,
    conv: CskhConversation,
    for_staff: bool,
) -> CskhConversationSummary:
    loc = session.get(OrgLocation, conv.location_id) if conv.location_id else None
    order = session.get(CommerceOrder, conv.order_id) if conv.order_id else None
    cust = session.get(StorefrontCustomerAccount, conv.customer_account_id) if for_staff else None
    staff = (
        session.get(AuthUser, conv.assigned_staff_user_id)
        if (for_staff and conv.assigned_staff_user_id)
        else None
    )
    customer_phone: str | None = None
    customer_email: str | None = None
    if for_staff and cust is not None:
        primary_phone, _, _ = _resolve_customer_suggested_phone_and_address(
            session,
            source_namespace=conv.source_namespace,
            account=cust,
            linked_order=order,
            ticket_contact_phone=conv.contact_phone,
        )
        customer_phone = primary_phone
        customer_email = cust.email_normalized

    return CskhConversationSummary(
        conversation_id=conv.public_id,
        subject=conv.subject,
        topic_category=conv.topic_category or "GENERAL",  # type: ignore[arg-type]
        contact_phone=conv.contact_phone,
        preferred_contact_method=conv.preferred_contact_method or "WEB_AND_PHONE",  # type: ignore[arg-type]
        has_attachments=_conversation_has_attachments(session, conv_id=int(conv.id), for_staff=for_staff),
        ticket_status=conv.ticket_status,  # type: ignore[arg-type]
        priority=conv.priority,  # type: ignore[arg-type]
        location_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        order_id=order.public_id if order else None,
        order_code=order.order_code if order else None,
        customer_display_name=cust.full_name if cust else None,
        customer_phone=customer_phone,
        customer_email=customer_email,
        assigned_staff_username=staff.username if staff else None,
        last_seq=int(conv.last_seq),
        unread_count=int(conv.staff_unread_count if for_staff else conv.customer_unread_count),
        last_message_preview=conv.last_message_preview,
        last_message_at=conv.last_message_at,
        created_at=conv.created_at,
    )


def _serialize_detail(
    session: Session,
    *,
    conv: CskhConversation,
    for_staff: bool,
) -> CskhConversationDetail:
    msg_stmt = select(CskhMessage).where(CskhMessage.conversation_id == conv.id)
    att_stmt = select(CskhAttachment).where(
        CskhAttachment.conversation_id == conv.id,
        CskhAttachment.status == "ATTACHED",
    )
    if not for_staff:
        # Strict SQL-level isolation: internal notes never enter customer memory/DTOs!
        msg_stmt = msg_stmt.where(CskhMessage.visibility == "PUBLIC_THREAD")
        att_stmt = att_stmt.where(CskhAttachment.visibility == "PUBLIC_THREAD")
    msgs = list(session.scalars(msg_stmt.order_by(CskhMessage.seq.asc())).all())
    atts = list(session.scalars(att_stmt.order_by(CskhAttachment.created_at.asc())).all())
    atts_by_msg: dict[int, list[CskhAttachmentPublic]] = {}
    for a in atts:
        if a.message_id is None:
            continue
        atts_by_msg.setdefault(int(a.message_id), []).append(
            CskhAttachmentPublic(
                attachment_id=a.public_id,
                original_filename=a.original_filename,
                detected_mime=a.detected_mime,
                size_bytes=int(a.size_bytes),
                has_thumbnail=bool(a.thumbnail_relpath),
                visibility=a.visibility,  # type: ignore[arg-type]
                created_at=a.created_at,
            )
        )
    summary = _serialize_summary(session, conv=conv, for_staff=for_staff)
    dossier: CskhCustomerContactDossier | None = None
    if for_staff:
        cust = session.get(StorefrontCustomerAccount, conv.customer_account_id)
        linked_order = session.get(CommerceOrder, conv.order_id) if conv.order_id else None
        dossier = _build_customer_contact_dossier(session, conv=conv, cust=cust, linked_order=linked_order)

    return CskhConversationDetail(
        **summary.model_dump(),
        customer_contact=dossier,
        messages=[
            CskhMessagePublic(
                message_id=m.public_id,
                seq=int(m.seq),
                sender_type=m.sender_type,
                sender_display_name=m.sender_display_name,
                visibility=m.visibility,  # type: ignore[arg-type]
                body_text=m.body_text,
                order_card=_build_order_card(session, order_public_id=m.order_card_ref_id),
                attachments=atts_by_msg.get(int(m.id), []),
                created_at=m.created_at,
            )
            for m in msgs
        ],
    )


def customer_get_support_prefill(
    session: Session,
    *,
    customer: CustomerPrincipal,
) -> CustomerSupportPrefillResponse:
    ns = customer.source_namespace
    account = session.get(StorefrontCustomerAccount, customer.id)
    suggested_phone, _, _ = _resolve_customer_suggested_phone_and_address(
        session,
        source_namespace=ns,
        account=account,
        linked_order=None,
        ticket_contact_phone=None,
    )
    orders = list(
        session.scalars(
            select(CommerceOrder)
            .where(
                CommerceOrder.source_namespace == ns,
                CommerceOrder.customer_account_id == customer.id,
            )
            .order_by(desc(CommerceOrder.created_at))
            .limit(8)
        ).all()
    )
    loc_ids = {int(o.fulfilling_location_id) for o in orders}
    loc_map = (
        {
            int(loc.id): loc
            for loc in session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids))).all()
        }
        if loc_ids
        else {}
    )
    recent_orders: list[CustomerSupportPrefillOrder] = []
    for o in orders:
        loc = loc_map.get(int(o.fulfilling_location_id))
        recent_orders.append(
            CustomerSupportPrefillOrder(
                order_id=o.public_id,
                order_code=o.order_code,
                location_id=loc.public_id if loc else None,
                location_name=loc.location_name if loc else "Chi nhánh xử lý",
                order_status=o.order_status,
                fulfillment_status=o.fulfillment_status,
                total_payable_vnd=int(o.total_payable_vnd),
                created_at=o.created_at,
            )
        )
    return CustomerSupportPrefillResponse(
        full_name=account.full_name if account is not None else customer.full_name,
        email=account.email_normalized if account is not None else customer.email,
        suggested_phone=suggested_phone,
        recent_orders=recent_orders,
    )


def customer_create_ticket(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CustomerCreateTicketRequest,
) -> CskhConversationDetail:
    ns = customer.source_namespace
    body = payload.message_text.strip()
    unique_att_ids = list(dict.fromkeys(aid.strip() for aid in payload.attachment_ids if aid and aid.strip()))
    if not body and not unique_att_ids:
        raise AppServiceError(422, "EMPTY_MESSAGE", "Vui lòng nhập nội dung cần hỗ trợ hoặc đính kèm hình ảnh/tệp minh chứng.")

    validated_input_phone = normalize_and_validate_vn_phone(payload.contact_phone)

    loc_db_id: int | None = None
    order_db_id: int | None = None
    order_pub: str | None = None
    linked_order: CommerceOrder | None = None
    if payload.order_id:
        order = session.scalar(
            select(CommerceOrder).where(
                CommerceOrder.source_namespace == ns,
                CommerceOrder.public_id == payload.order_id,
                CommerceOrder.customer_account_id == customer.id,
            )
        )
        if order is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên kết.")
        linked_order = order
        order_db_id = int(order.id)
        order_pub = order.public_id
        loc_db_id = int(order.fulfilling_location_id)
    elif payload.location_id:
        loc = session.scalar(
            select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == payload.location_id)
        )
        if loc is not None:
            loc_db_id = int(loc.id)

    # Strict ownership check on all requested STAGED draft attachments BEFORE creating the conversation
    staged_attachments: list[CskhAttachment] = []
    for att_pub in unique_att_ids:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == att_pub,
                CskhAttachment.source_namespace == ns,
                CskhAttachment.conversation_id.is_(None),
                CskhAttachment.uploaded_by_type == "CUSTOMER",
                CskhAttachment.uploaded_by_ref_id == customer.public_id,
                CskhAttachment.status == "STAGED",
            )
        )
        if att is None:
            raise AppServiceError(
                404,
                "ATTACHMENT_NOT_FOUND",
                "Không tìm thấy tệp đính kèm hợp lệ hoặc tệp đã hết hạn. Vui lòng tải lại.",
            )
        staged_attachments.append(att)

    account = session.get(StorefrontCustomerAccount, customer.id)
    effective_phone = validated_input_phone
    if effective_phone is None:
        fallback_phone, _, _ = _resolve_customer_suggested_phone_and_address(
            session,
            source_namespace=ns,
            account=account,
            linked_order=linked_order,
            ticket_contact_phone=None,
        )
        effective_phone = fallback_phone
    elif account is not None and not (account.phone_normalized and account.phone_normalized.strip()):
        account.phone_normalized = effective_phone
        account.updated_at = _now()

    now = _now()
    preview_text = body or (
        f"[Đã đính kèm {len(staged_attachments)} tệp minh chứng]" if staged_attachments else "[Yêu cầu hỗ trợ]"
    )
    conv = CskhConversation(
        public_id=f"cskh_{secrets.token_hex(10)}",
        tenant_id=customer.tenant_id,
        source_namespace=ns,
        customer_account_id=customer.id,
        location_id=loc_db_id,
        order_id=order_db_id,
        subject=payload.subject.strip(),
        topic_category=payload.topic_category,
        contact_phone=effective_phone,
        preferred_contact_method=payload.preferred_contact_method,
        ticket_status="OPEN",
        priority="NORMAL",
        last_seq=1,
        customer_unread_count=0,
        staff_unread_count=1,
        last_message_preview=preview_text[:200],
        last_message_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    session.flush()
    msg = CskhMessage(
        public_id=f"cmsg_{secrets.token_hex(10)}",
        conversation_id=conv.id,
        seq=1,
        sender_type="CUSTOMER",
        sender_customer_id=customer.id,
        sender_display_name=customer.full_name,
        visibility="PUBLIC_THREAD",
        body_text=body,
        client_message_id=payload.client_message_id,
        order_card_ref_id=order_pub,
        created_at=now,
    )
    session.add(msg)
    session.flush()

    for att in staged_attachments:
        att.conversation_id = conv.id
        att.message_id = msg.id
        att.visibility = "PUBLIC_THREAD"
        att.status = "ATTACHED"

    record_cskh_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=int(conv.id),
        audience="BOTH",
        event_type="ticket_created",
        payload={
            "conversation_id": conv.public_id,
            "subject": conv.subject,
            "customer_display_name": customer.full_name,
            "contact_phone": effective_phone,
            "topic_category": conv.topic_category,
        },
    )
    session.commit()
    notify_cskh_subscribers()
    return _serialize_detail(session, conv=conv, for_staff=False)


def customer_list_tickets(session: Session, *, customer: CustomerPrincipal) -> list[CskhConversationSummary]:
    rows = session.scalars(
        select(CskhConversation)
        .where(
            CskhConversation.source_namespace == customer.source_namespace,
            CskhConversation.customer_account_id == customer.id,
        )
        .order_by(desc(CskhConversation.last_message_at))
        .limit(50)
    ).all()
    return [_serialize_summary(session, conv=r, for_staff=False) for r in rows]


def customer_get_ticket(session: Session, *, customer: CustomerPrincipal, conversation_id: str) -> CskhConversationDetail:
    conv = session.scalar(
        select(CskhConversation).where(
            CskhConversation.source_namespace == customer.source_namespace,
            CskhConversation.public_id == conversation_id,
            CskhConversation.customer_account_id == customer.id,
        )
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy yêu cầu hỗ trợ.")
    had_unread = int(conv.customer_unread_count) > 0
    if had_unread:
        conv.customer_unread_count = 0
        record_cskh_event_in_tx(
            session,
            source_namespace=conv.source_namespace,
            conversation_id=int(conv.id),
            audience="BOTH",
            event_type="read_updated",
            payload={"conversation_id": conv.public_id, "reader_type": "CUSTOMER"},
        )
        session.commit()
        notify_cskh_subscribers()
    return _serialize_detail(session, conv=conv, for_staff=False)


def customer_send_message(
    session: Session,
    *,
    customer: CustomerPrincipal,
    conversation_id: str,
    payload: CskhSendMessageRequest,
) -> CskhMessagePublic:
    conv = session.scalar(
        select(CskhConversation)
        .where(
            CskhConversation.source_namespace == customer.source_namespace,
            CskhConversation.public_id == conversation_id,
            CskhConversation.customer_account_id == customer.id,
        )
        .with_for_update()
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy yêu cầu hỗ trợ.")
    body = payload.body_text.strip()
    unique_att_ids = list(dict.fromkeys(aid.strip() for aid in payload.attachment_ids if aid and aid.strip()))
    if not body and not unique_att_ids:
        raise AppServiceError(422, "EMPTY_MESSAGE", "Vui lòng nhập nội dung hoặc đính kèm tệp.")
    order_ref: str | None = None
    if payload.attach_order_id:
        ord_ok = session.scalar(
            select(CommerceOrder.public_id).where(
                CommerceOrder.source_namespace == customer.source_namespace,
                CommerceOrder.public_id == payload.attach_order_id,
                CommerceOrder.customer_account_id == customer.id,
            )
        )
        if ord_ok is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng để gắn thẻ.")
        order_ref = str(ord_ok)

    # Strict ownership validation for all attachments before mutating state
    staged_attachments: list[CskhAttachment] = []
    for att_pub in unique_att_ids:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == att_pub,
                CskhAttachment.source_namespace == customer.source_namespace,
                or_(
                    CskhAttachment.conversation_id == conv.id,
                    CskhAttachment.conversation_id.is_(None),
                ),
                CskhAttachment.uploaded_by_type == "CUSTOMER",
                CskhAttachment.uploaded_by_ref_id == customer.public_id,
                CskhAttachment.status == "STAGED",
            )
        )
        if att is None:
            raise AppServiceError(
                404,
                "ATTACHMENT_NOT_FOUND",
                "Không tìm thấy tệp đính kèm hợp lệ.",
            )
        staged_attachments.append(att)

    now = _now()
    conv.last_seq = int(conv.last_seq) + 1
    conv.staff_unread_count = int(conv.staff_unread_count) + 1
    if conv.ticket_status == "WAITING_CUSTOMER":
        conv.ticket_status = "IN_PROGRESS"
    conv.last_message_preview = (body or f"[Đã gửi {len(staged_attachments)} tệp đính kèm]")[:200]
    conv.last_message_at = now
    conv.updated_at = now
    msg = CskhMessage(
        public_id=f"cmsg_{secrets.token_hex(10)}",
        conversation_id=conv.id,
        seq=conv.last_seq,
        sender_type="CUSTOMER",
        sender_customer_id=customer.id,
        sender_display_name=customer.full_name,
        # Force PUBLIC_THREAD regardless of client input!
        visibility="PUBLIC_THREAD",
        body_text=body,
        client_message_id=payload.client_message_id,
        order_card_ref_id=order_ref,
        created_at=now,
    )
    session.add(msg)
    session.flush()
    attached: list[CskhAttachmentPublic] = []
    for att in staged_attachments:
        att.conversation_id = conv.id
        att.message_id = msg.id
        att.visibility = "PUBLIC_THREAD"
        att.status = "ATTACHED"
        attached.append(
            CskhAttachmentPublic(
                attachment_id=att.public_id,
                original_filename=att.original_filename,
                detected_mime=att.detected_mime,
                size_bytes=int(att.size_bytes),
                has_thumbnail=bool(att.thumbnail_relpath),
                visibility="PUBLIC_THREAD",
                created_at=att.created_at,
            )
        )
    record_cskh_event_in_tx(
        session,
        source_namespace=conv.source_namespace,
        conversation_id=int(conv.id),
        audience="BOTH",
        event_type="message_created",
        payload={
            "conversation_id": conv.public_id,
            "seq": msg.seq,
            "sender_type": "CUSTOMER",
            "subject": conv.subject,
            "customer_display_name": customer.full_name,
            "contact_phone": conv.contact_phone or customer.phone,
        },
    )
    session.commit()
    notify_cskh_subscribers()
    return CskhMessagePublic(
        message_id=msg.public_id,
        seq=msg.seq,
        sender_type=msg.sender_type,
        sender_display_name=msg.sender_display_name,
        visibility="PUBLIC_THREAD",
        body_text=msg.body_text,
        order_card=_build_order_card(session, order_public_id=order_ref),
        attachments=attached,
        created_at=msg.created_at,
    )


# --- Staff Operations ---
def staff_list_tickets(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    ticket_status: str | None = None,
) -> list[CskhConversationSummary]:
    ns = resolve_sales_source_profile(settings).source_namespace
    stmt = select(CskhConversation).where(CskhConversation.source_namespace == ns)
    if not _can_staff_manage_all(user):
        scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
        if not scope.allowed_location_ids:
            return []
        stmt = stmt.where(CskhConversation.location_id.in_(scope.allowed_location_ids))
    if ticket_status:
        stmt = stmt.where(CskhConversation.ticket_status == ticket_status)
    rows = session.scalars(stmt.order_by(desc(CskhConversation.last_message_at)).limit(100)).all()
    return [_serialize_summary(session, conv=r, for_staff=True) for r in rows]


def staff_get_ticket(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    conversation_id: str,
) -> CskhConversationDetail:
    ns = resolve_sales_source_profile(settings).source_namespace
    conv = session.scalar(
        select(CskhConversation).where(
            CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id
        )
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    had_unread = int(conv.staff_unread_count) > 0
    if had_unread:
        conv.staff_unread_count = 0
        record_cskh_event_in_tx(
            session,
            source_namespace=conv.source_namespace,
            conversation_id=int(conv.id),
            audience="STAFF_ONLY",
            event_type="read_updated",
            payload={"conversation_id": conv.public_id, "reader_type": "STAFF"},
        )
        session.commit()
        notify_cskh_subscribers()
    return _serialize_detail(session, conv=conv, for_staff=True)


def staff_send_message(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    conversation_id: str,
    payload: CskhSendMessageRequest,
) -> CskhMessagePublic:
    ns = resolve_sales_source_profile(settings).source_namespace
    conv = session.scalar(
        select(CskhConversation)
        .where(CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id)
        .with_for_update()
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    body = payload.body_text.strip()
    unique_att_ids = list(dict.fromkeys(aid.strip() for aid in payload.attachment_ids if aid and aid.strip()))
    if not body and not unique_att_ids:
        raise AppServiceError(422, "EMPTY_MESSAGE", "Vui lòng nhập nội dung phản hồi.")

    staged_attachments: list[CskhAttachment] = []
    for att_pub in unique_att_ids:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == att_pub,
                CskhAttachment.source_namespace == ns,
                CskhAttachment.conversation_id == conv.id,
                CskhAttachment.uploaded_by_type == "STAFF",
                CskhAttachment.uploaded_by_ref_id == str(user.id),
                CskhAttachment.visibility == payload.visibility,
                CskhAttachment.status == "STAGED",
            )
        )
        if att is None:
            raise AppServiceError(404, "ATTACHMENT_NOT_FOUND", "Không tìm thấy tệp đính kèm hợp lệ.")
        staged_attachments.append(att)

    is_internal = payload.visibility == "STAFF_INTERNAL_NOTE"
    now = _now()
    conv.last_seq = int(conv.last_seq) + 1
    if not is_internal:
        conv.customer_unread_count = int(conv.customer_unread_count) + 1
        conv.last_message_preview = (body or f"[Đã gửi {len(staged_attachments)} tệp đính kèm]")[:200]
        if conv.ticket_status == "OPEN":
            conv.ticket_status = "IN_PROGRESS"
        conv.last_message_at = now
    conv.updated_at = now
    msg = CskhMessage(
        public_id=f"cmsg_{secrets.token_hex(10)}",
        conversation_id=conv.id,
        seq=conv.last_seq,
        sender_type="STAFF",
        sender_staff_user_id=user.id,
        sender_display_name=user.display_name,
        visibility=payload.visibility,
        body_text=body,
        client_message_id=payload.client_message_id,
        created_at=now,
    )
    session.add(msg)
    session.flush()
    attached: list[CskhAttachmentPublic] = []
    for att in staged_attachments:
        att.message_id = msg.id
        att.status = "ATTACHED"
        attached.append(
            CskhAttachmentPublic(
                attachment_id=att.public_id,
                original_filename=att.original_filename,
                detected_mime=att.detected_mime,
                size_bytes=int(att.size_bytes),
                has_thumbnail=bool(att.thumbnail_relpath),
                visibility=att.visibility,  # type: ignore[arg-type]
                created_at=att.created_at,
            )
        )
    record_cskh_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=int(conv.id),
        audience="STAFF_ONLY" if is_internal else "BOTH",
        event_type="internal_note_created" if is_internal else "message_created",
        payload={
            "conversation_id": conv.public_id,
            "seq": msg.seq,
            "sender_type": "STAFF",
            "visibility": payload.visibility,
        },
    )
    session.commit()
    notify_cskh_subscribers()
    return CskhMessagePublic(
        message_id=msg.public_id,
        seq=msg.seq,
        sender_type="STAFF",
        sender_display_name=msg.sender_display_name,
        visibility=payload.visibility,
        body_text=msg.body_text,
        attachments=attached,
        created_at=msg.created_at,
    )


def staff_assign_ticket(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    conversation_id: str,
    payload: StaffAssignTicketRequest,
) -> CskhConversationSummary:
    ns = resolve_sales_source_profile(settings).source_namespace
    conv = session.scalar(
        select(CskhConversation)
        .where(CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id)
        .with_for_update()
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    old_loc = conv.location_id
    old_staff = conv.assigned_staff_user_id
    new_loc: int | None = old_loc
    if payload.location_id is not None:
        if payload.location_id == "":
            if not _can_staff_manage_all(user):
                raise LocationAccessDeniedError("Chỉ quản trị CSKH toàn chuỗi mới được đưa yêu cầu về hàng chờ chung.")
            new_loc = None
        else:
            if not _can_staff_manage_all(user):
                raise LocationAccessDeniedError("Chỉ quản trị CSKH toàn chuỗi mới được chuyển yêu cầu sang chi nhánh khác.")
            target_loc = session.scalar(
                select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == payload.location_id)
            )
            if target_loc is None:
                raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh chuyển giao.")
            new_loc = int(target_loc.id)
    now = _now()
    conv.location_id = new_loc
    if payload.assigned_staff_user_id is not None:
        assignee = session.get(AuthUser, payload.assigned_staff_user_id)
        if assignee is None or not assignee.is_active:
            raise AppServiceError(404, "STAFF_NOT_FOUND", "Không tìm thấy nhân viên phụ trách hợp lệ.")
        from app.modules.auth.schemas import get_permissions_for_role

        assignee_perms = get_permissions_for_role(assignee.role, location_access_mode=assignee.location_access_mode)
        if assignee.role != "admin" and "cskh:use" not in assignee_perms:
            raise AppServiceError(422, "STAFF_NO_CSKH_PERMISSION", "Nhân viên được chọn không có quyền xử lý CSKH.")
        conv.assigned_staff_user_id = assignee.id
    conv.updated_at = now
    session.add(
        CskhAssignmentAudit(
            conversation_id=conv.id,
            actor_user_id=user.id,
            from_location_id=old_loc,
            to_location_id=new_loc,
            from_staff_user_id=old_staff,
            to_staff_user_id=conv.assigned_staff_user_id,
            note_vi=payload.note_vi,
            created_at=now,
        )
    )
    record_cskh_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=int(conv.id),
        audience="STAFF_ONLY",
        event_type="assignment_changed",
        payload={"conversation_id": conv.public_id, "to_location_id": new_loc},
    )
    session.commit()
    notify_cskh_subscribers()
    return _serialize_summary(session, conv=conv, for_staff=True)


def staff_update_ticket_status(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    conversation_id: str,
    payload: StaffUpdateTicketStatusRequest,
) -> CskhConversationSummary:
    ns = resolve_sales_source_profile(settings).source_namespace
    conv = session.scalar(
        select(CskhConversation).where(CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id)
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    conv.ticket_status = payload.ticket_status
    if payload.priority is not None:
        conv.priority = payload.priority
    conv.updated_at = _now()
    record_cskh_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=int(conv.id),
        audience="BOTH",
        event_type="status_changed",
        payload={"conversation_id": conv.public_id, "ticket_status": conv.ticket_status},
    )
    session.commit()
    notify_cskh_subscribers()
    return _serialize_summary(session, conv=conv, for_staff=True)


def staff_suggest_ai_reply(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
    conversation_id: str,
) -> dict[str, Any]:
    """Opt-in grounded draft suggestion using ONLY this thread + public order card (never auto-sends!)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    conv = session.scalar(
        select(CskhConversation).where(CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id)
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    recent = list(
        session.scalars(
            select(CskhMessage)
            .where(CskhMessage.conversation_id == conv.id, CskhMessage.visibility == "PUBLIC_THREAD")
            .order_by(desc(CskhMessage.seq))
            .limit(8)
        ).all()
    )
    recent.reverse()
    order = session.get(CommerceOrder, conv.order_id) if conv.order_id else None
    context_lines = [f"{m.sender_type}: {m.body_text}" for m in recent]
    if order is not None:
        context_lines.append(
            f"Đơn {order.order_code}: trạng thái đơn={order.order_status}, thanh toán={order.payment_status}, giao nhận={order.fulfillment_status}."
        )
    try:
        from app.ai.router import get_ai_provider

        provider = get_ai_provider(settings)
        if not provider.is_configured:
            raise RuntimeError("AI_UNCONFIGURED")
        with get_ai_rate_limiter().acquire():
            draft = provider.generate_insight(
                system_prompt=(
                    "Bạn là trợ lý CSKH bán lẻ tiếng Việt. Hãy soạn một gợi ý phản hồi lịch sự, "
                    "ngắn gọn, CHỈ dựa trên thông tin đơn hàng và hội thoại bên dưới. Không hứa hẹn hoàn tiền "
                    "hoặc giao hàng ngoài trạng thái đã xác nhận."
                ),
                user_prompt="\n".join(context_lines),
            )
        return {"available": True, "draft_reply_vi": draft, "auto_sent": False}
    except Exception:
        return {
            "available": False,
            "draft_reply_vi": (
                "Cảm ơn anh/chị đã liên hệ cửa hàng. Chúng tôi đã tiếp nhận yêu cầu và đang kiểm tra "
                "chi tiết đơn hàng để phản hồi sớm nhất."
            ),
            "auto_sent": False,
        }
