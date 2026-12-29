"""Staff CSKH router (/api/v1/cskh/staff/*), strictly enforcing branch scope & cskh:manage_all."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Path as FastApiPath, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.dependencies import extract_bearer_token, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.cskh.models import CskhAttachment, CskhConversation
from app.modules.cskh.realtime import stream_staff_cskh_sse
from app.modules.cskh.schemas import (
    CskhAttachmentPublic,
    CskhConversationDetail,
    CskhConversationSummary,
    CskhMessagePublic,
    CskhSendMessageRequest,
    StaffAssignTicketRequest,
    StaffUpdateTicketStatusRequest,
)
from app.modules.cskh.service import (
    MAX_CSKH_ATTACHMENT_BYTES,
    _assert_staff_conversation_access,
    delete_staged_cskh_attachment,
    resolve_safe_cskh_path,
    staff_assign_ticket,
    staff_get_ticket,
    staff_list_tickets,
    staff_send_message,
    staff_suggest_ai_reply,
    staff_update_ticket_status,
    store_validated_cskh_attachment,
)
from app.modules.sales.profiles import resolve_sales_source_profile

cskh_staff_router = APIRouter(
    prefix="/api/v1/cskh/staff",
    tags=["CSKH Staff"],
)

_require_cskh = require_permission("cskh:use")
_ID_PAT = r"^[A-Za-z0-9._:-]{4,64}$"
_ATT_PAT = r"^catt_[0-9a-f]{16,24}$"
_INLINE_IMAGE_MIMES = {"image/webp", "image/jpeg", "image/png"}


@cskh_staff_router.get("/tickets", response_model=list[CskhConversationSummary])
def staff_list_tickets_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
    ticket_status: str | None = Query(default=None, max_length=24),
) -> list[CskhConversationSummary]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return staff_list_tickets(session, settings=settings, user=current_user, ticket_status=ticket_status)


@cskh_staff_router.get("/tickets/{conversation_id}", response_model=CskhConversationDetail)
def staff_get_ticket_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhConversationDetail:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return staff_get_ticket(session, settings=settings, user=current_user, conversation_id=conversation_id)


@cskh_staff_router.post(
    "/tickets/{conversation_id}/messages",
    response_model=CskhMessagePublic,
    status_code=status.HTTP_201_CREATED,
)
def staff_send_message_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CskhSendMessageRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhMessagePublic:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return staff_send_message(
            session, settings=settings, user=current_user, conversation_id=conversation_id, payload=payload
        )


@cskh_staff_router.post("/tickets/{conversation_id}/assign", response_model=CskhConversationSummary)
def staff_assign_ticket_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: StaffAssignTicketRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhConversationSummary:
    with session_scope(settings) as session:
        return staff_assign_ticket(
            session, settings=settings, user=current_user, conversation_id=conversation_id, payload=payload
        )


@cskh_staff_router.patch("/tickets/{conversation_id}/status", response_model=CskhConversationSummary)
def staff_update_status_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: StaffUpdateTicketStatusRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CskhConversationSummary:
    with session_scope(settings) as session:
        return staff_update_ticket_status(
            session, settings=settings, user=current_user, conversation_id=conversation_id, payload=payload
        )


@cskh_staff_router.post("/tickets/{conversation_id}/ai-suggest")
def staff_ai_suggest_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return staff_suggest_ai_reply(
            session, settings=settings, user=current_user, conversation_id=conversation_id
        )


@cskh_staff_router.post("/attachments", response_model=CskhAttachmentPublic, status_code=status.HTTP_201_CREATED)
async def staff_upload_attachment_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
    conversation_id: str = Form(...),
    visibility: Literal["PUBLIC_THREAD", "STAFF_INTERNAL_NOTE"] = Form(default="PUBLIC_THREAD"),
    file: UploadFile = File(...),
) -> CskhAttachmentPublic:
    ns = resolve_sales_source_profile(settings).source_namespace
    raw = await file.read(MAX_CSKH_ATTACHMENT_BYTES + 1)
    with session_scope(settings) as session:
        conv = session.scalar(
            select(CskhConversation).where(
                CskhConversation.source_namespace == ns,
                CskhConversation.public_id == conversation_id.strip(),
            )
        )
        if conv is None:
            raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại CSKH.")
        _assert_staff_conversation_access(session, ns=ns, user=current_user, conversation=conv)
        return store_validated_cskh_attachment(
            session,
            settings=settings,
            conversation=conv,
            source_namespace=ns,
            uploaded_by_type="STAFF",
            uploaded_by_ref_id=str(current_user.id),
            visibility=visibility,
            original_filename=file.filename,
            raw_bytes=raw,
        )


@cskh_staff_router.delete("/attachments/{attachment_id}")
def staff_delete_staged_attachment_endpoint(
    attachment_id: Annotated[str, FastApiPath(pattern=_ATT_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        return delete_staged_cskh_attachment(
            session,
            settings=settings,
            source_namespace=ns,
            attachment_id=attachment_id,
            uploaded_by_type="STAFF",
            uploaded_by_ref_id=str(current_user.id),
            staff_user=current_user,
        )


@cskh_staff_router.get("/attachments/{attachment_id}/{action}")
def staff_download_attachment_endpoint(
    attachment_id: Annotated[str, FastApiPath(pattern=_ATT_PAT)],
    action: Literal["download", "thumbnail"],
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    settings: Annotated[Settings, Depends(get_settings)],
    inline: bool = Query(default=False),
) -> FileResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        att = session.scalar(
            select(CskhAttachment).where(
                CskhAttachment.public_id == attachment_id,
                CskhAttachment.source_namespace == ns,
                CskhAttachment.status != "DELETED",
            )
        )
        if att is None:
            raise AppServiceError(404, "ATTACHMENT_NOT_FOUND", "Không tìm thấy tệp đính kèm.")
        if att.conversation_id is None:
            if (
                att.status != "STAGED"
                or att.uploaded_by_type != "STAFF"
                or att.uploaded_by_ref_id != str(current_user.id)
            ):
                raise AppServiceError(404, "ATTACHMENT_NOT_FOUND", "Không tìm thấy tệp đính kèm.")
        else:
            conv = session.get(CskhConversation, att.conversation_id)
            if conv is None:
                raise AppServiceError(404, "TICKET_NOT_FOUND", "Không tìm thấy hội thoại liên quan.")
            _assert_staff_conversation_access(session, ns=ns, user=current_user, conversation=conv)

        if action == "thumbnail":
            if not att.thumbnail_relpath:
                raise AppServiceError(404, "THUMBNAIL_NOT_FOUND", "Tệp không có ảnh thu nhỏ.")
            path = resolve_safe_cskh_path(settings, att.thumbnail_relpath)
            mime = "image/webp"
            disp = "inline"
            csp = "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; sandbox"
        else:
            path = resolve_safe_cskh_path(settings, att.storage_relpath)
            mime = att.detected_mime
            if inline and mime in _INLINE_IMAGE_MIMES:
                disp = "inline"
                csp = "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; sandbox"
            else:
                ascii_name = att.original_filename.encode("ascii", "replace").decode("ascii").replace('"', "_")
                disp = f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(att.original_filename)}'
                csp = "sandbox; default-src 'none'"
        if not path.is_file():
            raise AppServiceError(404, "ATTACHMENT_MISSING", "Tệp không còn tồn tại.")

    return FileResponse(
        path=path,
        media_type=mime,
        headers={
            "Content-Disposition": disp,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": csp,
        },
    )


@cskh_staff_router.get("/stream")
async def staff_cskh_sse_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_cskh)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    since_event_id: int = Query(default=0, ge=0),
) -> StreamingResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    return StreamingResponse(
        stream_staff_cskh_sse(
            settings=settings,
            source_namespace=ns,
            raw_token=raw_token,
            user_id=current_user.id,
            since_event_id=since_event_id,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )
