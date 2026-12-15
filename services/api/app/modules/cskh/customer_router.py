"""Customer-facing CSKH router (/api/v1/storefront/cskh/*)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Path as FastApiPath, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.commerce.customer_auth import CustomerPrincipal, extract_customer_bearer, require_customer
from app.modules.cskh.models import CskhAttachment, CskhConversation
from app.modules.cskh.realtime import stream_customer_cskh_sse
from app.modules.cskh.schemas import (
    CskhAttachmentPublic,
    CskhConversationDetail,
    CskhConversationSummary,
    CskhMessagePublic,
    CskhSendMessageRequest,
    CustomerCreateTicketRequest,
)
from app.modules.cskh.service import (
    MAX_CSKH_ATTACHMENT_BYTES,
    customer_create_ticket,
    customer_get_ticket,
    customer_list_tickets,
    customer_send_message,
    resolve_safe_cskh_path,
    store_validated_cskh_attachment,
)
from fastapi import Request

cskh_customer_router = APIRouter(
    prefix="/api/v1/storefront/cskh",
    tags=["Storefront CSKH"],
)

_ID_PAT = r"^[A-Za-z0-9._:-]{4,64}$"


@cskh_customer_router.get("/tickets", response_model=list[CskhConversationSummary])
def customer_list_tickets_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[CskhConversationSummary]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return customer_list_tickets(session, customer=customer)


@cskh_customer_router.post("/tickets", response_model=CskhConversationDetail, status_code=status.HTTP_201_CREATED)
def customer_create_ticket_endpoint(
    response: Response,
    payload: CustomerCreateTicketRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhConversationDetail:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return customer_create_ticket(session, customer=customer, payload=payload)


@cskh_customer_router.get("/tickets/{conversation_id}", response_model=CskhConversationDetail)
def customer_get_ticket_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhConversationDetail:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return customer_get_ticket(session, customer=customer, conversation_id=conversation_id)


@cskh_customer_router.post("/tickets/{conversation_id}/messages", response_model=CskhMessagePublic, status_code=status.HTTP_201_CREATED)
def customer_send_message_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CskhSendMessageRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhMessagePublic:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return customer_send_message(session, customer=customer, conversation_id=conversation_id, payload=payload)


@cskh_customer_router.post("/attachments", response_model=CskhAttachmentPublic, status_code=status.HTTP_201_CREATED)
async def customer_upload_attachment_endpoint(
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    conversation_id: str = Form(...),
    file: UploadFile = File(...),
) -> CskhAttachmentPublic:
    raw = await file.read(MAX_CSKH_ATTACHMENT_BYTES + 1)
    with session_scope(settings) as session:
        conv = session.scalar(
            select(CskhConversation).where(
                CskhConversation.source_namespace == customer.source_namespace,
                CskhConversation.public_id == conversation_id.strip(),
                CskhConversation.customer_account_id == customer.id,
            )
        )
        if conv is None:
            raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại hỗ trợ.")
        return store_validated_cskh_attachment(
            session,
            settings=settings,
            conversation=conv,
            uploaded_by_type="CUSTOMER",
            uploaded_by_ref_id=customer.public_id,
            visibility="PUBLIC_THREAD",
            original_filename=file.filename,
            raw_bytes=raw,
        )


@cskh_customer_router.get("/attachments/{attachment_id}/{action}")
def customer_download_attachment_endpoint(
    attachment_id: Annotated[str, FastApiPath(pattern=r"^catt_[0-9a-f]{16,24}$")],
    action: Literal["download", "thumbnail"],
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    with session_scope(settings) as session:
        att = session.scalar(
            select(CskhAttachment)
            .join(CskhConversation, CskhConversation.id == CskhAttachment.conversation_id)
            .where(
                CskhAttachment.public_id == attachment_id,
                CskhAttachment.visibility == "PUBLIC_THREAD",
                CskhConversation.customer_account_id == customer.id,
                CskhConversation.source_namespace == customer.source_namespace,
            )
        )
        if att is None:
            raise AppServiceError(404, "ATTACHMENT_NOT_FOUND", "Không tìm thấy tệp đính kèm.")
        if action == "thumbnail":
            if not att.thumbnail_relpath:
                raise AppServiceError(404, "THUMBNAIL_NOT_FOUND", "Tệp không có ảnh thu nhỏ.")
            path = resolve_safe_cskh_path(settings, att.thumbnail_relpath)
            mime = "image/webp"
            disp = "inline"
        else:
            path = resolve_safe_cskh_path(settings, att.storage_relpath)
            mime = att.detected_mime
            from urllib.parse import quote
            ascii_name = att.original_filename.encode("ascii", "replace").decode("ascii").replace('"', "_")
            disp = f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(att.original_filename)}'
        if not path.is_file():
            raise AppServiceError(404, "ATTACHMENT_MISSING", "Tệp không còn tồn tại.")
    return FileResponse(
        path=path,
        media_type=mime,
        headers={
            "Content-Disposition": disp,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )


@cskh_customer_router.get("/stream")
async def customer_cskh_sse_endpoint(
    request: Request,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    since_event_id: int = Query(default=0, ge=0),
) -> StreamingResponse:
    raw_token = extract_customer_bearer(request) or ""
    return StreamingResponse(
        stream_customer_cskh_sse(
            settings=settings,
            source_namespace=customer.source_namespace,
            raw_token=raw_token,
            customer_id=customer.id,
            since_event_id=since_event_id,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )
