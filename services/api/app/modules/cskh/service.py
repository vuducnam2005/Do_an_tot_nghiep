"""Core service logic for isolated Public Customer Support (CSKH).

Security invariants:
- Completely isolated from internal msg_* tables/threads.
- Customer queries filter visibility == 'PUBLIC_THREAD' at SQL layer (zero STAFF_INTERNAL_NOTE leak).
- Staff branch managers only see conversations currently assigned to their branches (unassigned NULL queue requires cskh:manage_all).
- Reassigning a conversation writes an immutable audit row and revokes old branch REST/download/SSE access instantly.
- Attachments validate magic bytes, strip image EXIF via Pillow, block SVG/HTML/executables, and live under settings.cskh_storage_dir.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
from pathlib import Path
import re
import secrets
from typing import Any

from PIL import Image, ImageOps
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ai.rate_limiter import get_ai_rate_limiter
from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import CommerceOrder, StorefrontCustomerAccount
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
    CskhMessagePublic,
    CskhOrderCardSummary,
    CskhSendMessageRequest,
    CustomerCreateTicketRequest,
    StaffAssignTicketRequest,
    StaffUpdateTicketStatusRequest,
)
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

Image.MAX_IMAGE_PIXELS = 25_000_000
MAX_CSKH_ATTACHMENT_BYTES = 5 * 1024 * 1024
_ALLOWED_IMG = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}
_SAFE_FILENAME_RE = re.compile(r"[^\w.\-\u00C0-\u1EF9 ]+", re.UNICODE)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_filename(name: str | None) -> str:
    base = Path((name or "tep-minh-chung").replace("\\", "/")).name
    base = _SAFE_FILENAME_RE.sub("_", base).strip(" .")
    return (base or "tep-minh-chung")[:160]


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


def store_validated_cskh_attachment(
    session: Session,
    *,
    settings: Settings,
    conversation: CskhConversation,
    uploaded_by_type: str,
    uploaded_by_ref_id: str,
    visibility: str,
    original_filename: str | None,
    raw_bytes: bytes,
) -> CskhAttachmentPublic:
    if not raw_bytes or len(raw_bytes) > MAX_CSKH_ATTACHMENT_BYTES:
        raise AppServiceError(413, "ATTACHMENT_TOO_LARGE", "Tệp đính kèm CSKH phải nhỏ hơn hoặc bằng 5 MB.")
    head = raw_bytes.lstrip()[:256].lower()
    if head.startswith((b"<svg", b"<?xml", b"<!doctype", b"<html", b"mz", b"\x7felf")):
        raise AppServiceError(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ chấp nhận ảnh JPG, PNG, WebP hoặc tài liệu PDF.")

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
        source_namespace=conversation.source_namespace,
        conversation_id=conversation.id,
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


def _build_order_card(session: Session, *, order_public_id: str | None) -> CskhOrderCardSummary | None:
    if not order_public_id:
        return None
    order = session.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_public_id))
    if order is None:
        return None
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


def _serialize_summary(
    session: Session,
    *,
    conv: CskhConversation,
    for_staff: bool,
) -> CskhConversationSummary:
    loc = session.get(OrgLocation, conv.location_id) if conv.location_id else None
    order = session.get(CommerceOrder, conv.order_id) if conv.order_id else None
    cust = session.get(StorefrontCustomerAccount, conv.customer_account_id) if for_staff else None
    staff = session.get(AuthUser, conv.assigned_staff_user_id) if (for_staff and conv.assigned_staff_user_id) else None
    return CskhConversationSummary(
        conversation_id=conv.public_id,
        subject=conv.subject,
        ticket_status=conv.ticket_status,  # type: ignore[arg-type]
        priority=conv.priority,  # type: ignore[arg-type]
        location_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        order_id=order.public_id if order else None,
        order_code=order.order_code if order else None,
        customer_display_name=cust.full_name if cust else None,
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
    return CskhConversationDetail(
        **summary.model_dump(),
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


def customer_create_ticket(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CustomerCreateTicketRequest,
) -> CskhConversationDetail:
    ns = customer.source_namespace
    loc_db_id: int | None = None
    order_db_id: int | None = None
    order_pub: str | None = None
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
        order_db_id = int(order.id)
        order_pub = order.public_id
        loc_db_id = int(order.fulfilling_location_id)
    elif payload.location_id:
        loc = session.scalar(
            select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == payload.location_id)
        )
        if loc is not None:
            loc_db_id = int(loc.id)

    now = _now()
    conv = CskhConversation(
        public_id=f"cskh_{secrets.token_hex(10)}",
        tenant_id=customer.tenant_id,
        source_namespace=ns,
        customer_account_id=customer.id,
        location_id=loc_db_id,
        order_id=order_db_id,
        subject=payload.subject.strip(),
        ticket_status="OPEN",
        priority="NORMAL",
        last_seq=1,
        customer_unread_count=0,
        staff_unread_count=1,
        last_message_preview=payload.message_text.strip()[:200],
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
        body_text=payload.message_text.strip(),
        client_message_id=payload.client_message_id,
        order_card_ref_id=order_pub,
        created_at=now,
    )
    session.add(msg)
    record_cskh_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=int(conv.id),
        audience="BOTH",
        event_type="ticket_created",
        payload={"conversation_id": conv.public_id, "subject": conv.subject},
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
    conv.customer_unread_count = 0
    session.commit()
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
    if not body and not payload.attachment_ids:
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
    now = _now()
    conv.last_seq = int(conv.last_seq) + 1
    conv.staff_unread_count = int(conv.staff_unread_count) + 1
    if conv.ticket_status == "WAITING_CUSTOMER":
        conv.ticket_status = "IN_PROGRESS"
    conv.last_message_preview = (body or "[Tệp đính kèm]")[:200]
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
    for att_pub in payload.attachment_ids:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == att_pub,
                CskhAttachment.conversation_id == conv.id,
                CskhAttachment.uploaded_by_type == "CUSTOMER",
                CskhAttachment.uploaded_by_ref_id == customer.public_id,
                CskhAttachment.status == "STAGED",
            )
        )
        if att is not None:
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
        payload={"conversation_id": conv.public_id, "seq": msg.seq, "sender_type": "CUSTOMER"},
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
        select(CskhConversation).where(CskhConversation.source_namespace == ns, CskhConversation.public_id == conversation_id)
    )
    if conv is None:
        raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
    _assert_staff_conversation_access(session, ns=ns, user=user, conversation=conv)
    conv.staff_unread_count = 0
    session.commit()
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
    if not body and not payload.attachment_ids:
        raise AppServiceError(422, "EMPTY_MESSAGE", "Vui lòng nhập nội dung phản hồi.")
    is_internal = payload.visibility == "STAFF_INTERNAL_NOTE"
    now = _now()
    conv.last_seq = int(conv.last_seq) + 1
    if not is_internal:
        conv.customer_unread_count = int(conv.customer_unread_count) + 1
        conv.last_message_preview = (body or "[Tệp đính kèm]")[:200]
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
    for att_pub in payload.attachment_ids:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == att_pub,
                CskhAttachment.conversation_id == conv.id,
                CskhAttachment.uploaded_by_type == "STAFF",
                CskhAttachment.uploaded_by_ref_id == str(user.id),
                CskhAttachment.visibility == payload.visibility,
                CskhAttachment.status == "STAGED",
            )
        )
        if att is not None:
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
        payload={"conversation_id": conv.public_id, "seq": msg.seq, "visibility": payload.visibility},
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
