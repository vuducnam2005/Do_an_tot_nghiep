"""Pydantic schemas for Internal Messaging (/api/v1/messages/*)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ConversationType = Literal[
    "DIRECT",
    "STORE_GROUP",
    "EXEC_GROUP",
    "WORK_THREAD",
    "ANNOUNCEMENT",
]
MemberRole = Literal["OWNER", "ADMIN", "MEMBER", "READ_ONLY"]
MessageType = Literal[
    "TEXT",
    "MEDIA",
    "BUSINESS_CARD",
    "SYSTEM_EVENT",
    "ANNOUNCEMENT",
]
WorkEntityType = Literal[
    "BRANCH_REQUEST",
    "DAILY_CLOSING",
    "INVENTORY_ITEM",
    "REPORT",
    "TASK",
]
BusinessCardType = Literal[
    "PRODUCT",
    "INVENTORY_LOT",
    "BRANCH_REQUEST",
    "DAILY_CLOSING",
    "REPORT_EXPORT",
    "ALERT_TASK",
    "POLICY_DIRECTIVE",
]
AttachmentFileKind = Literal["IMAGE", "PDF", "SPREADSHEET", "DOCUMENT"]
DeliveryState = Literal["SAVED", "DELIVERED", "READ"]
MessagingAiMode = Literal["SUMMARIZE", "EXTRACT_TASKS", "DRAFT_REPLY", "EXPLAIN_CARD"]

EDIT_WINDOW_MINUTES = 15
RECALL_WINDOW_HOURS = 24
PRESENCE_ONLINE_TIMEOUT_SECONDS = 60
TYPING_TIMEOUT_SECONDS = 8
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_FILES_PER_MESSAGE = 5
MAX_TOTAL_MESSAGE_BYTES = 25 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS: tuple[str, ...] = (
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".pdf",
    ".xlsx",
    ".csv",
    ".docx",
)


def _validate_clean_str(
    value: str,
    *,
    label: str,
    min_len: int,
    max_len: int,
    allow_newlines: bool = False,
) -> str:
    if "\x00" in value:
        raise ValueError(f"{label} chứa ký tự không hợp lệ.")
    if not allow_newlines:
        if any(ord(ch) < 32 and ch != "\t" for ch in value):
            raise ValueError(f"{label} chứa ký tự điều khiển không hợp lệ.")
        cleaned = " ".join(value.strip().split())
    else:
        if any(ord(ch) < 32 and ch not in ("\n", "\r", "\t") for ch in value):
            raise ValueError(f"{label} chứa ký tự điều khiển không hợp lệ.")
        cleaned = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{label} không được vượt quá {max_len} ký tự.")
    return cleaned


class MessagingPolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_file_bytes: int = MAX_ATTACHMENT_BYTES
    max_files_per_send: int = MAX_FILES_PER_MESSAGE
    max_total_bytes_per_send: int = MAX_TOTAL_MESSAGE_BYTES
    allowed_extensions: list[str] = Field(default_factory=lambda: list(ALLOWED_ATTACHMENT_EXTENSIONS))
    edit_window_minutes: int = EDIT_WINDOW_MINUTES
    recall_window_hours: int = RECALL_WINDOW_HOURS
    presence_online_timeout_seconds: int = PRESENCE_ONLINE_TIMEOUT_SECONDS
    typing_timeout_seconds: int = TYPING_TIMEOUT_SECONDS
    new_member_history_policy: Literal["FROM_JOIN_TIME"] = "FROM_JOIN_TIME"
    antivirus_scanning_enabled: bool = False
    end_to_end_encrypted: bool = False
    protection_summary_vi: str


class DirectoryUserItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: str
    role_label_vi: str
    location_access_mode: str
    location_ids: list[str]
    location_names: list[str]
    is_online: bool = False
    last_seen_at: datetime | None = None


class DirectoryListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[DirectoryUserItem]
    can_broadcast: bool = False
    can_manage_groups: bool = False


class ParticipantItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: str
    member_role: MemberRole
    is_active: bool
    is_online: bool = False
    last_seen_at: datetime | None = None
    is_typing: bool = False
    last_read_seq: int = 0
    last_delivered_seq: int = 0
    announcement_ack_seq: int = 0
    announcement_ack_at: datetime | None = None
    location_names: list[str] = Field(default_factory=list)


class AttachmentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attachment_id: str
    original_filename: str
    detected_mime: str
    file_kind: AttachmentFileKind
    size_bytes: int
    image_width: int | None = None
    image_height: int | None = None
    has_thumbnail: bool = False
    download_url: str
    thumbnail_url: str | None = None
    uploaded_by_display_name: str | None = None
    created_at: datetime


class BusinessCardRefInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_type: BusinessCardType
    entity_id: str = Field(min_length=1, max_length=128)


class BusinessCardMetricPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    value: str


class BusinessCardSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_type: BusinessCardType
    entity_id: str
    title: str
    subtitle: str | None = None
    status_label_vi: str | None = None
    status_tone: Literal["neutral", "success", "warning", "danger", "info"] = "neutral"
    location_name: str | None = None
    metrics_preview: list[BusinessCardMetricPair] = Field(default_factory=list)
    target_href: str | None = None
    access_status: Literal["ACCESSIBLE", "PERMISSION_DENIED", "NOT_FOUND"] = "ACCESSIBLE"
    cost_visibility: Literal["VISIBLE", "RESTRICTED"] = "RESTRICTED"


class ReactionSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emoji: str
    count: int
    reacted_by_me: bool = False
    reactor_names: list[str] = Field(default_factory=list)


class ReplyPreviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: str
    seq: int
    sender_display_name: str
    body_excerpt: str
    is_recalled: bool = False
    has_attachments: bool = False


class MessageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: str
    conversation_id: str
    seq: int
    sender_user_id: int | None = None
    sender_username: str | None = None
    sender_display_name: str
    sender_role: str | None = None
    message_type: MessageType
    body_text: str | None = None
    client_message_id: str | None = None
    reply_to: ReplyPreviewItem | None = None
    forwarded_from_message_id: str | None = None
    mentions: list[int] = Field(default_factory=list)
    attachments: list[AttachmentItem] = Field(default_factory=list)
    business_card: BusinessCardSummary | None = None
    reactions: list[ReactionSummaryItem] = Field(default_factory=list)
    is_pinned: bool = False
    is_edited: bool = False
    edited_at: datetime | None = None
    is_recalled: bool = False
    recalled_at: datetime | None = None
    can_edit: bool = False
    can_recall: bool = False
    delivery_state: DeliveryState = "SAVED"
    read_by_count: int = 0
    created_at: datetime


class ConversationSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: str
    conversation_type: ConversationType
    title: str
    subtitle: str | None = None
    description: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    work_entity_type: WorkEntityType | None = None
    work_entity_id: str | None = None
    work_entity_href: str | None = None
    last_seq: int = 0
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    unread_count: int = 0
    is_pinned: bool = False
    is_muted: bool = False
    my_member_role: MemberRole = "MEMBER"
    can_send: bool = True
    can_manage_members: bool = False
    requires_announcement_ack: bool = False
    my_announcement_acked: bool = False
    announcement_acked_count: int = 0
    announcement_total_recipients: int = 0
    participant_count: int = 0
    peer_user_id: int | None = None
    peer_online: bool = False
    peer_last_seen_at: datetime | None = None
    typing_display_names: list[str] = Field(default_factory=list)
    participants: list[ParticipantItem] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ConversationSummaryItem]
    total_unread_messages: int = 0
    unread_conversations_count: int = 0
    unacked_announcements_count: int = 0
    latest_event_id: int = 0


class MessageListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationSummaryItem
    items: list[MessageItem]
    pinned_messages: list[MessageItem] = Field(default_factory=list)
    has_more_older: bool = False
    oldest_seq: int | None = None
    newest_seq: int | None = None
    latest_event_id: int = 0


class ConversationMediaResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    images: list[AttachmentItem] = Field(default_factory=list)
    files: list[AttachmentItem] = Field(default_factory=list)
    business_cards: list[MessageItem] = Field(default_factory=list)


class CreateDirectConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_user_id: int = Field(ge=1)


class CreateGroupConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_type: Literal["STORE_GROUP", "EXEC_GROUP", "ANNOUNCEMENT"]
    title: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    location_id: str | None = Field(default=None, max_length=40)
    member_user_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _validate_clean_str(value, label="Tên hội thoại", min_len=2, max_len=160)

    @field_validator("description")
    @classmethod
    def _clean_desc(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_clean_str(value, label="Mô tả hội thoại", min_len=1, max_len=500)


class OpenWorkThreadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_entity_type: WorkEntityType
    work_entity_id: str = Field(min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=160)


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_text: str | None = Field(default=None, max_length=4000)
    client_message_id: str | None = Field(default=None, min_length=4, max_length=64)
    reply_to_message_id: str | None = Field(default=None, max_length=32)
    attachment_ids: list[str] = Field(default_factory=list, max_length=MAX_FILES_PER_MESSAGE)
    mentions: list[int] = Field(default_factory=list, max_length=30)
    business_card: BusinessCardRefInput | None = None

    @field_validator("body_text")
    @classmethod
    def _clean_body(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_clean_str(
            value,
            label="Nội dung tin nhắn",
            min_len=1,
            max_len=4000,
            allow_newlines=True,
        )

    @model_validator(mode="after")
    def _require_content(self) -> SendMessageRequest:
        if not self.body_text and not self.attachment_ids and self.business_card is None:
            raise ValueError("Tin nhắn cần có nội dung chữ, tệp/ảnh đính kèm hoặc thẻ nghiệp vụ.")
        return self


class EditMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_text: str = Field(min_length=1, max_length=4000)

    @field_validator("body_text")
    @classmethod
    def _clean_body(cls, value: str) -> str:
        return _validate_clean_str(
            value,
            label="Nội dung tin nhắn",
            min_len=1,
            max_len=4000,
            allow_newlines=True,
        )


class ReactionToggleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emoji: str = Field(min_length=1, max_length=16)


class ForwardMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_conversation_id: str = Field(min_length=8, max_length=32)
    note_text: str | None = Field(default=None, max_length=500)

    @field_validator("note_text")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_clean_str(
            value,
            label="Lời nhắn chuyển tiếp",
            min_len=1,
            max_len=500,
            allow_newlines=True,
        )


class MarkReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_read_seq: int = Field(ge=0)


class MarkDeliveredRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_delivered_seq: int = Field(ge=0)


class UpdateConversationPrefsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_pinned: bool | None = None
    is_muted: bool | None = None


class ManageMembersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    add_user_ids: list[int] = Field(default_factory=list, max_length=50)
    remove_user_id: int | None = Field(default=None, ge=1)


class TypingPingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_typing: bool = True


class PresenceHeartbeatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    server_time: datetime


class CreateWorkFromMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_type: Literal["CREATE_TASK", "CREATE_BRANCH_REQUEST"]
    title: str = Field(min_length=3, max_length=180)
    description_vi: str | None = Field(default=None, max_length=1500)
    location_id: str | None = Field(default=None, max_length=40)
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "HIGH"
    due_date: date | None = None
    assignee_user_id: int | None = Field(default=None, ge=1)
    request_type: Literal[
        "REPLENISHMENT_REQUEST",
        "STOCK_TRANSFER_REQUEST",
        "EXPIRY_DAMAGE_HANDLING",
    ] = "REPLENISHMENT_REQUEST"
    product_id: str | None = Field(default=None, max_length=128)
    requested_quantity: int | None = Field(default=None, ge=1, le=1_000_000)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _validate_clean_str(value, label="Tiêu đề công việc", min_len=3, max_len=180)


class CreateWorkFromMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_type: Literal["CREATE_TASK", "CREATE_BRANCH_REQUEST"]
    created_id: str
    target_href: str
    summary_vi: str
    system_message: MessageItem


class ShareReportToConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    export_id: str = Field(min_length=8, max_length=32)
    note_text: str | None = Field(default=None, max_length=500)


class MessagingAiAssistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: MessagingAiMode
    focus_message_id: str | None = Field(default=None, max_length=32)
    user_instruction: str | None = Field(default=None, max_length=400)


class MessagingAiAssistResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: MessagingAiMode
    is_ai_generated: bool = True
    ai_label_vi: str = "Nội dung do trợ lý AI gợi ý — cần người dùng kiểm tra trước khi sử dụng"
    summary_vi: str
    items_vi: list[str] = Field(default_factory=list)
    draft_text_vi: str | None = None
    limitations_vi: list[str] = Field(default_factory=list)
    cited_message_seqs: list[int] = Field(default_factory=list)
    provider_status: Literal["LLM_GENERATED", "FALLBACK_LOCAL_SUMMARY"] = "LLM_GENERATED"
