"""FastAPI router for Internal Messaging (/api/v1/messages/*) including SSE stream & authenticated attachments."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Path as FastApiPath,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import (
    extract_bearer_token,
    require_permission,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.messaging.ai_helper import run_messaging_ai_assist
from app.modules.messaging.directive_schemas import (
    DirectiveFilter,
    DirectiveItem,
    DirectiveListResponse,
    IssueDirectiveRequest,
)
from app.modules.messaging.directives import confirm_directive, issue_directive, list_directives
from app.modules.messaging.realtime import stream_messaging_sse
from app.modules.messaging.schemas import (
    AttachmentItem,
    ConversationListResponse,
    ConversationMediaResponse,
    ConversationSummaryItem,
    CreateDirectConversationRequest,
    CreateGroupConversationRequest,
    CreateWorkFromMessageRequest,
    CreateWorkFromMessageResponse,
    DirectoryListResponse,
    EditMessageRequest,
    ForwardMessageRequest,
    MAX_ATTACHMENT_BYTES,
    ManageMembersRequest,
    MarkDeliveredRequest,
    MarkReadRequest,
    MessageItem,
    MessageListResponse,
    MessagingAiAssistRequest,
    MessagingAiAssistResponse,
    MessagingPolicyResponse,
    OpenWorkThreadRequest,
    PresenceHeartbeatResponse,
    ReactionToggleRequest,
    SendMessageRequest,
    ShareReportToConversationRequest,
    TypingPingRequest,
    UpdateConversationPrefsRequest,
)
from app.modules.messaging.service import (
    acknowledge_announcement,
    create_direct_conversation,
    create_group_conversation,
    create_work_from_message,
    edit_message,
    forward_message,
    get_messaging_policy,
    hide_message_for_self,
    list_conversation_media,
    list_conversation_messages,
    list_conversations,
    list_messaging_directory,
    load_attachment_for_download,
    manage_conversation_members,
    mark_conversation_delivered,
    mark_conversation_read,
    open_or_create_work_thread,
    ping_typing_state,
    recall_message,
    record_presence_heartbeat,
    send_message,
    share_report_to_conversation,
    toggle_pin_message,
    toggle_reaction,
    update_conversation_prefs,
    upload_conversation_attachment,
)
from app.modules.sales.profiles import resolve_sales_source_profile

_CONV_ID_PATTERN = r"^mconv_[0-9a-f]{16,24}$"
_MSG_ID_PATTERN = r"^mmsg_[0-9a-f]{16,24}$"
_ATT_ID_PATTERN = r"^matt_[0-9a-f]{16,24}$"

_DIRECTIVE_ID_PATTERN = r"^mdir_[0-9a-f]{16,24}$"

_require_msg_use = require_permission("messages:use")
# Head office and the people who run a store; counter staff and viewers have no part in directives
_require_directives = require_permission("decisions:acknowledge")
_require_broadcast = require_permission("messages:broadcast")

messaging_router = APIRouter(
    prefix="/api/v1/messages",
    tags=["Internal Team Messaging"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@messaging_router.get(
    "/policy",
    response_model=MessagingPolicyResponse,
    summary="Chính sách dung lượng, thời hạn sửa/thu hồi và mức bảo vệ của kênh Trao đổi nội bộ",
)
def get_policy_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_msg_use)],
) -> MessagingPolicyResponse:
    return get_messaging_policy()


@messaging_router.get(
    "/directives",
    response_model=DirectiveListResponse,
    summary="Kế hoạch và chính sách đã ban hành trong phạm vi của tài khoản",
)
def list_directives_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_directives)],
    settings: Annotated[Settings, Depends(get_settings)],
    show: Annotated[DirectiveFilter, Query()] = "ALL",
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    directive_id: Annotated[
        str | None, Query(pattern=_DIRECTIVE_ID_PATTERN, description="Chỉ lấy một chính sách, khi mở từ liên kết")
    ] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DirectiveListResponse:
    with session_scope(settings) as session:
        return list_directives(
            session,
            settings=settings,
            current_user=current_user,
            show=show,
            location_id=location_id,
            directive_id=directive_id,
            page=page,
            page_size=page_size,
        )


@messaging_router.post(
    "/directives",
    response_model=DirectiveItem,
    status_code=status.HTTP_201_CREATED,
    summary="Ban hành kế hoạch hoặc chính sách cho toàn chuỗi hoặc các cơ sở được chọn",
)
def issue_directive_endpoint(
    payload: IssueDirectiveRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_broadcast)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DirectiveItem:
    with session_scope(settings) as session:
        return issue_directive(session, settings=settings, current_user=current_user, payload=payload)


@messaging_router.post(
    "/directives/{directive_id}/confirm",
    response_model=DirectiveItem,
    summary="Quản lý cơ sở xác nhận đã nhận và triển khai",
)
def confirm_directive_endpoint(
    directive_id: Annotated[str, FastApiPath(pattern=_DIRECTIVE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_directives)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DirectiveItem:
    with session_scope(settings) as session:
        return confirm_directive(session, settings=settings, current_user=current_user, directive_id=directive_id)


@messaging_router.get(
    "/directory",
    response_model=DirectoryListResponse,
    summary="Danh sách thành viên được phép nhắn tin hoặc mời vào nhóm theo phạm vi cửa hàng",
)
def list_directory_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DirectoryListResponse:
    with session_scope(settings) as session:
        return list_messaging_directory(session, settings=settings, current_user=current_user)


@messaging_router.post(
    "/presence/heartbeat",
    response_model=PresenceHeartbeatResponse,
    summary="Gửi tín hiệu trực tuyến thực tế (timeout 60 giây)",
)
def presence_heartbeat_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PresenceHeartbeatResponse:
    with session_scope(settings) as session:
        return record_presence_heartbeat(session, settings=settings, current_user=current_user)


@messaging_router.get(
    "/stream",
    summary="Luồng sự kiện thời gian thực (SSE) có kiểm chứng phiên sống và quyền thành viên",
)
async def stream_events_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    since_event_id: int = Query(default=0, ge=0),
) -> StreamingResponse:
    effective_since = since_event_id
    if last_event_id and last_event_id.strip().isdigit():
        effective_since = max(effective_since, int(last_event_id.strip()))
    profile = resolve_sales_source_profile(settings, None)
    return StreamingResponse(
        stream_messaging_sse(
            settings=settings,
            source_namespace=profile.source_namespace,
            raw_access_token=raw_token,
            user_id=current_user.id,
            since_event_id=effective_since,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@messaging_router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="Danh sách hội thoại của người dùng kèm số tin chưa đọc và trạng thái xác nhận thông báo",
)
def list_conversations_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
    conversation_type: str | None = Query(default=None, max_length=24),
    q: str | None = Query(default=None, max_length=120),
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
) -> ConversationListResponse:
    with session_scope(settings) as session:
        return list_conversations(
            session,
            settings=settings,
            current_user=current_user,
            conversation_type=conversation_type,
            q=q,
            unread_only=unread_only,
            limit=limit,
        )


@messaging_router.post(
    "/conversations/direct",
    response_model=ConversationSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Mở hoặc tạo hội thoại trực tiếp 1:1",
)
def create_direct_endpoint(
    payload: CreateDirectConversationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return create_direct_conversation(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/group",
    response_model=ConversationSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo nhóm cửa hàng, nhóm điều hành hoặc kênh Thông báo",
)
def create_group_endpoint(
    payload: CreateGroupConversationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return create_group_conversation(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/work-thread",
    response_model=ConversationSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Mở hoặc tạo luồng trao đổi gắn với đề xuất, chốt sổ, tồn kho, báo cáo hoặc công việc",
)
def open_work_thread_endpoint(
    payload: OpenWorkThreadRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return open_or_create_work_thread(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@messaging_router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListResponse,
    summary="Lấy lịch sử tin nhắn theo phân trang cursor và tìm kiếm trong hội thoại",
)
def list_messages_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
    before_seq: int | None = Query(default=None, ge=1),
    after_seq: int | None = Query(default=None, ge=0),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=40, ge=1, le=100),
) -> MessageListResponse:
    with session_scope(settings) as session:
        return list_conversation_messages(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            before_seq=before_seq,
            after_seq=after_seq,
            q=q,
            limit=limit,
        )


@messaging_router.get(
    "/conversations/{conversation_id}/media",
    response_model=ConversationMediaResponse,
    summary="Danh sách Ảnh, Tệp và Thẻ công việc đã chia sẻ trong hội thoại",
)
def list_media_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationMediaResponse:
    with session_scope(settings) as session:
        return list_conversation_media(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageItem,
    status_code=status.HTTP_201_CREATED,
    summary="Gửi tin nhắn chữ, ảnh/tệp hoặc thẻ nghiệp vụ (có chống trùng client_message_id)",
)
def send_message_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: SendMessageRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return send_message(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/read",
    summary="Cập nhật mốc tin đã đọc thực tế khi người dùng mở xem",
)
def mark_read_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: MarkReadRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    with session_scope(settings) as session:
        return mark_conversation_read(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/delivered",
    summary="Xác nhận phiên người nhận đã nhận tin nhắn",
)
def mark_delivered_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: MarkDeliveredRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    with session_scope(settings) as session:
        return mark_conversation_delivered(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/ack",
    response_model=ConversationSummaryItem,
    summary="Xác nhận đã đọc thông báo nội bộ",
)
def ack_announcement_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return acknowledge_announcement(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
        )


@messaging_router.patch(
    "/conversations/{conversation_id}/prefs",
    response_model=ConversationSummaryItem,
    summary="Ghim hoặc tắt thông báo hội thoại",
)
def update_prefs_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: UpdateConversationPrefsRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return update_conversation_prefs(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/members",
    response_model=ConversationSummaryItem,
    summary="Thêm hoặc gỡ thành viên trong nhóm hội thoại",
)
def manage_members_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: ManageMembersRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationSummaryItem:
    with session_scope(settings) as session:
        return manage_conversation_members(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/typing",
    response_model=PresenceHeartbeatResponse,
    summary="Báo trạng thái đang nhập (tự tắt sau 8 giây)",
)
def typing_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: TypingPingRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PresenceHeartbeatResponse:
    with session_scope(settings) as session:
        return ping_typing_state(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/pins/{message_id}",
    summary="Ghim hoặc bỏ ghim tin nhắn trong hội thoại",
)
def toggle_pin_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    with session_scope(settings) as session:
        return toggle_pin_message(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            message_id=message_id,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/share-report",
    response_model=MessageItem,
    status_code=status.HTTP_201_CREATED,
    summary="Gửi tệp báo cáo Excel/CSV hiện có vào hội thoại",
)
def share_report_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: ShareReportToConversationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return share_report_to_conversation(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.post(
    "/conversations/{conversation_id}/ai-assist",
    response_model=MessagingAiAssistResponse,
    summary="Trợ lý AI tùy chọn theo yêu cầu (tóm tắt, trích việc, soạn nháp, giải thích thẻ)",
)
def ai_assist_endpoint(
    conversation_id: Annotated[str, FastApiPath(pattern=_CONV_ID_PATTERN)],
    payload: MessagingAiAssistRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessagingAiAssistResponse:
    with session_scope(settings) as session:
        return run_messaging_ai_assist(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            payload=payload,
        )


@messaging_router.patch(
    "/items/{message_id}",
    response_model=MessageItem,
    summary="Chỉnh sửa tin nhắn của chính mình (trong thời hạn quy định)",
)
def edit_message_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    payload: EditMessageRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return edit_message(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
            payload=payload,
        )


@messaging_router.post(
    "/items/{message_id}/recall",
    response_model=MessageItem,
    summary="Thu hồi tin nhắn của chính mình (trong thời hạn quy định)",
)
def recall_message_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return recall_message(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
        )


@messaging_router.post(
    "/items/{message_id}/hide",
    summary="Xóa tin nhắn khỏi phía người dùng hiện tại",
)
def hide_message_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    with session_scope(settings) as session:
        return hide_message_for_self(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
        )


@messaging_router.post(
    "/items/{message_id}/reactions",
    response_model=MessageItem,
    summary="Thêm hoặc gỡ biểu cảm (reaction) trên tin nhắn",
)
def toggle_reaction_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    payload: ReactionToggleRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return toggle_reaction(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
            payload=payload,
        )


@messaging_router.post(
    "/items/{message_id}/forward",
    response_model=MessageItem,
    status_code=status.HTTP_201_CREATED,
    summary="Chuyển tiếp tin nhắn vào hội thoại được phép",
)
def forward_message_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    payload: ForwardMessageRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageItem:
    with session_scope(settings) as session:
        return forward_message(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
            payload=payload,
        )


@messaging_router.post(
    "/items/{message_id}/create-work",
    response_model=CreateWorkFromMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo công việc vận hành hoặc đề xuất chi nhánh trực tiếp từ tin nhắn",
)
def create_work_endpoint(
    message_id: Annotated[str, FastApiPath(pattern=_MSG_ID_PATTERN)],
    payload: CreateWorkFromMessageRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateWorkFromMessageResponse:
    with session_scope(settings) as session:
        return create_work_from_message(
            session,
            settings=settings,
            current_user=current_user,
            message_id=message_id,
            payload=payload,
        )


@messaging_router.post(
    "/attachments",
    response_model=AttachmentItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tải lên ảnh hoặc tệp đính kèm có kiểm tra magic bytes, kích thước và xóa EXIF",
)
async def upload_attachment_endpoint(
    conversation_id: Annotated[str, Form(pattern=_CONV_ID_PATTERN)],
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AttachmentItem:
    # Bounded read (+1 byte to detect oversize cleanly without buffering unbounded input)
    raw_bytes = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(raw_bytes) > MAX_ATTACHMENT_BYTES:
        raise AppServiceError(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code="ATTACHMENT_TOO_LARGE",
            message="Dung lượng mỗi tệp không được vượt quá 10 MB.",
        )
    with session_scope(settings) as session:
        return upload_conversation_attachment(
            session,
            settings=settings,
            current_user=current_user,
            conversation_id=conversation_id,
            original_filename=file.filename or "tep-dinh-kem",
            raw_bytes=raw_bytes,
        )


@messaging_router.get(
    "/attachments/{attachment_id}/download",
    summary="Tải xuống tệp đính kèm có kiểm tra quyền hội thoại hiện tại",
)
def download_attachment_endpoint(
    attachment_id: Annotated[str, FastApiPath(pattern=_ATT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    with session_scope(settings) as session:
        path, mime, display_name = load_attachment_for_download(
            session,
            settings=settings,
            current_user=current_user,
            attachment_id=attachment_id,
            thumbnail=False,
        )
    ascii_fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\;' else "_" for ch in display_name) or "attachment"
    utf8_name = quote(display_name, safe="")
    return FileResponse(
        path=path,
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_name}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@messaging_router.get(
    "/attachments/{attachment_id}/thumbnail",
    summary="Xem ảnh thu nhỏ (thumbnail) có kiểm tra quyền hội thoại hiện tại",
)
def thumbnail_attachment_endpoint(
    attachment_id: Annotated[str, FastApiPath(pattern=_ATT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_msg_use)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    with session_scope(settings) as session:
        path, mime, _ = load_attachment_for_download(
            session,
            settings=settings,
            current_user=current_user,
            attachment_id=attachment_id,
            thumbnail=True,
        )
    return FileResponse(
        path=path,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
