"""Pydantic v2 DTOs for Public Customer Support (CSKH), isolated from internal msg_* messaging."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TicketStatus = Literal["OPEN", "IN_PROGRESS", "WAITING_CUSTOMER", "RESOLVED"]
TicketPriority = Literal["NORMAL", "HIGH", "URGENT"]
MessageVisibility = Literal["PUBLIC_THREAD", "STAFF_INTERNAL_NOTE"]
TicketTopicCategory = Literal[
    "ORDER_DELIVERY",
    "PRODUCT_QUALITY",
    "RETURN_REFUND",
    "PAYMENT_VOUCHER",
    "GENERAL",
]
PreferredContactMethod = Literal["WEB_AND_PHONE", "PHONE_CALL", "ZALO_MESSAGE"]


class CskhOrderCardSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    order_code: str
    location_name: str
    order_status: str
    payment_status: str
    fulfillment_status: str
    total_payable_vnd: int


class CustomerSupportPrefillOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    order_code: str
    location_id: str | None = None
    location_name: str
    order_status: str
    fulfillment_status: str
    total_payable_vnd: int
    created_at: datetime


class CustomerSupportPrefillResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str
    email: str
    suggested_phone: str | None = None
    recent_orders: list[CustomerSupportPrefillOrder] = Field(default_factory=list)


class CskhCustomerContactDossier(BaseModel):
    """Comprehensive customer contact & order profile returned strictly on staff endpoints."""

    model_config = ConfigDict(extra="forbid")
    customer_public_id: str
    full_name: str
    primary_phone: str | None = None
    primary_phone_zalo_digits: str | None = None
    phone_source_label_vi: str | None = None
    ticket_contact_phone: str | None = None
    account_phone: str | None = None
    email: str
    preferred_contact_method: PreferredContactMethod = "WEB_AND_PHONE"
    preferred_contact_label_vi: str
    default_address_summary: str | None = None
    member_since: datetime
    total_orders_count: int = 0
    completed_orders_count: int = 0
    total_spent_vnd: int = 0
    recent_orders: list[CskhOrderCardSummary] = Field(default_factory=list)


class CskhAttachmentPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attachment_id: str
    original_filename: str
    detected_mime: str
    size_bytes: int
    has_thumbnail: bool
    visibility: MessageVisibility
    created_at: datetime


class CskhMessagePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str
    seq: int
    sender_type: str
    sender_display_name: str
    visibility: MessageVisibility
    body_text: str
    order_card: CskhOrderCardSummary | None = None
    attachments: list[CskhAttachmentPublic] = Field(default_factory=list)
    created_at: datetime


class CskhConversationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str
    subject: str
    topic_category: TicketTopicCategory = "GENERAL"
    contact_phone: str | None = None
    preferred_contact_method: PreferredContactMethod = "WEB_AND_PHONE"
    has_attachments: bool = False
    ticket_status: TicketStatus
    priority: TicketPriority
    location_id: str | None = None
    location_name: str | None = None
    order_id: str | None = None
    order_code: str | None = None
    customer_display_name: str | None = None
    customer_phone: str | None = None
    customer_email: str | None = None
    assigned_staff_username: str | None = None
    last_seq: int
    unread_count: int
    last_message_preview: str | None = None
    last_message_at: datetime
    created_at: datetime


class CskhConversationDetail(CskhConversationSummary):
    customer_contact: CskhCustomerContactDossier | None = None
    messages: list[CskhMessagePublic] = Field(default_factory=list)


class CustomerCreateTicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=3, max_length=180)
    message_text: str = Field(default="", max_length=3000)
    topic_category: TicketTopicCategory = "GENERAL"
    contact_phone: str | None = Field(default=None, max_length=32)
    preferred_contact_method: PreferredContactMethod = "WEB_AND_PHONE"
    attachment_ids: list[str] = Field(default_factory=list, max_length=5)
    location_id: str | None = Field(default=None, max_length=40)
    order_id: str | None = Field(default=None, max_length=40)
    client_message_id: str | None = Field(default=None, max_length=64)


class CskhSendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body_text: str = Field(default="", max_length=3000)
    visibility: MessageVisibility = "PUBLIC_THREAD"
    attachment_ids: list[str] = Field(default_factory=list, max_length=5)
    client_message_id: str | None = Field(default=None, max_length=64)
    attach_order_id: str | None = Field(default=None, max_length=40)


class StaffAssignTicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str | None = Field(default=None, max_length=40)
    assigned_staff_user_id: int | None = None
    note_vi: str | None = Field(default=None, max_length=300)


class StaffUpdateTicketStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_status: TicketStatus
    priority: TicketPriority | None = None
