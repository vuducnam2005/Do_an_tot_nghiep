from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VnpayReadiness(BaseModel):
    environment: Literal["sandbox"] = "sandbox"
    enabled: bool
    configured: bool
    live_payments_enabled: Literal[False] = False
    missing_or_invalid_fields: list[str]


class CreateSandboxAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sale_id: str = Field(pattern=r"^opso_[0-9a-f]{16,24}$")
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    bank_code: Literal["VNPAYQR", "VNBANK", "INTCARD"] | None = None


class SandboxAttemptView(BaseModel):
    attempt_id: str
    sale_id: str
    environment: Literal["sandbox"] = "sandbox"
    affects_revenue: Literal[False] = False
    amount_vnd: int
    currency: Literal["VND"] = "VND"
    status: Literal["PENDING", "SUCCEEDED", "FAILED", "REQUIRES_REVIEW", "EXPIRED"]
    review_reason: str | None
    expires_at: datetime
    payment_url: str | None


class VnpayIpnAck(BaseModel):
    RspCode: Literal["00", "01", "02", "04", "97", "99"]
    Message: str


class VnpayReturnView(BaseModel):
    signature_valid: bool
    payment_confirmed: Literal[False] = False
    message: str
