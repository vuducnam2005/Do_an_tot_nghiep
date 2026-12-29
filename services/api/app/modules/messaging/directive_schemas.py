"""Contracts of "Kế hoạch & Chính sách": what head office issued, for which stores, and who confirmed it."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.messaging.schemas import _validate_clean_str

DirectiveCategory = Literal["STOCK", "PRICE_PROMO", "REVENUE_OPS"]
DirectivePriority = Literal["URGENT", "IMPORTANT", "ROUTINE"]
DirectiveSource = Literal["MANUAL", "DECISION", "REPLENISHMENT_PLAN", "BRANCH_REQUEST"]
DirectivePhase = Literal["UPCOMING", "ACTIVE", "ENDED"]
DirectiveFilter = Literal["ALL", "UNCONFIRMED", "STOCK", "PRICE_PROMO", "REVENUE_OPS"]


class DirectiveFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A product name when one policy covers several products
    label: str = Field(max_length=300)
    value: str = Field(max_length=300)


class DirectiveDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["TRANSFER", "PURCHASE_ORDER", "PLAN", "PROPOSAL", "BRANCH_REQUEST"]
    code: str
    href: str


class DirectiveReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    acknowledged_at: datetime | None = None
    acknowledged_by_name: str | None = None


class DirectiveItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    directive_id: str
    code: str
    category: DirectiveCategory
    priority: DirectivePriority
    title: str
    body_text: str
    key_metric: str | None = None
    is_chain_wide: bool
    phase: DirectivePhase
    effective_from: date
    effective_to: date | None = None
    facts: list[DirectiveFact]
    documents: list[DirectiveDocument]
    source_type: DirectiveSource
    issued_by_user_id: int | None = None
    issued_by_name: str
    issued_at: datetime
    # Head office sees every store; a store sees only its own line
    receipts: list[DirectiveReceipt]
    store_count: int = Field(ge=0)
    needs_my_confirmation: bool


class DirectiveStore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    manager_name: str | None = None


class DirectiveListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[DirectiveItem]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    counts: dict[DirectiveFilter, int]
    can_issue: bool
    can_confirm: bool
    stores: list[DirectiveStore]


class IssueDirectiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: DirectiveCategory
    priority: DirectivePriority = "IMPORTANT"
    title: str = Field(max_length=180)
    body_text: str = Field(max_length=4000)
    key_metric: str | None = Field(default=None, max_length=200)
    # Empty means the whole chain
    location_ids: list[str] = Field(default_factory=list, max_length=50)
    effective_from: date | None = None
    effective_to: date | None = None
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")

    @field_validator("title")
    @classmethod
    def _v_title(cls, value: str) -> str:
        return _validate_clean_str(value, label="Tiêu đề", min_len=5, max_len=180)

    @field_validator("body_text")
    @classmethod
    def _v_body(cls, value: str) -> str:
        return _validate_clean_str(value, label="Nội dung chỉ đạo", min_len=5, max_len=4000, allow_newlines=True)

    @field_validator("key_metric")
    @classmethod
    def _v_metric(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_clean_str(value, label="Mục tiêu", min_len=1, max_len=200)

    @model_validator(mode="after")
    def _v_period(self) -> IssueDirectiveRequest:
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Ngày kết thúc phải sau ngày bắt đầu.")
        return self
