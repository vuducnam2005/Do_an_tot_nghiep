"""VNPAY PAY 2.1.0 sandbox protocol. No live endpoint or bundled credentials."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import ipaddress
import re
from typing import Iterable, Mapping
from urllib.parse import urlencode, urlsplit

from app.core.config import Settings
from app.core.errors import AppServiceError

SANDBOX_PAYMENT_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
SANDBOX_PAYMENT_URLS = frozenset({
    SANDBOX_PAYMENT_URL,
    "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html",
})
VNPAY_CALLBACK_PATH = "/api/v1/payments/vnpay/return"
VIETNAM_TZ = timezone(timedelta(hours=7))
ATTEMPT_LIFETIME = timedelta(minutes=15)
_UNSIGNED_KEYS = frozenset({"vnp_SecureHash", "vnp_SecureHashType"})
_KEY = re.compile(r"^vnp_[A-Za-z0-9_]{1,60}$")
_HASH = re.compile(r"^[0-9a-fA-F]{128}$")


@dataclass(frozen=True)
class SandboxConfig:
    tmn_code: str
    hash_secret: str = field(repr=False)
    return_url: str = ""
    pay_url: str = SANDBOX_PAYMENT_URL


def configuration_issues(settings: Settings) -> list[str]:
    """Return variable names only; never include configured values or secrets."""
    issues: list[str] = []
    if settings.vnpay_pay_url not in SANDBOX_PAYMENT_URLS:
        issues.append("VNPAY_SANDBOX_PAY_URL")
    if not re.fullmatch(r"[A-Za-z0-9]{8}", settings.vnpay_tmn_code):
        issues.append("VNPAY_TMN_CODE")
    secret = settings.vnpay_hash_secret
    if not 16 <= len(secret) <= 512 or any(ord(c) < 33 or ord(c) > 126 for c in secret):
        issues.append("VNPAY_HASH_SECRET")
    try:
        parsed = urlsplit(settings.vnpay_return_url)
        allowed = {urlsplit(origin).geturl().rstrip("/") for origin in settings.cors_origins}
        origin = f"{parsed.scheme}://{parsed.netloc}"
        valid_transport = parsed.scheme == "https" or (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
        )
        valid = (
            valid_transport and origin in allowed and parsed.username is None
            and parsed.password is None and parsed.path == VNPAY_CALLBACK_PATH
            and not parsed.query and not parsed.fragment
        )
        if not valid:
            issues.append("VNPAY_RETURN_URL")
    except ValueError:
        issues.append("VNPAY_RETURN_URL")
    return issues


def sandbox_config(settings: Settings) -> SandboxConfig:
    if not settings.vnpay_enabled or configuration_issues(settings):
        raise AppServiceError(
            503, "VNPAY_NOT_CONFIGURED",
            "Thanh toán trực tuyến chưa sẵn sàng. Vui lòng liên hệ quản trị viên.",
        )
    return SandboxConfig(
        settings.vnpay_tmn_code, settings.vnpay_hash_secret,
        settings.vnpay_return_url, settings.vnpay_pay_url,
    )


def sign_parameters(params: Mapping[str, str], secret: str) -> str:
    canonical = urlencode(sorted(
        (key, value) for key, value in params.items()
        if key not in _UNSIGNED_KEYS and value != ""
    ))
    return hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha512).hexdigest()


def verified_callback(pairs: Iterable[tuple[str, str]], config: SandboxConfig) -> dict[str, str]:
    params: dict[str, str] = {}
    size = 0
    for key, value in pairs:
        size += len(key.encode("utf-8")) + len(value.encode("utf-8"))
        if (key in params or not _KEY.fullmatch(key) or len(params) >= 32
                or size > 8192 or any(ord(c) < 32 for c in value)):
            raise ValueError("Invalid payment callback")
        params[key] = value
    supplied = params.get("vnp_SecureHash", "")
    if (not _HASH.fullmatch(supplied)
            or not hmac.compare_digest(sign_parameters(params, config.hash_secret), supplied.lower())
            or params.get("vnp_TmnCode") != config.tmn_code):
        raise ValueError("Invalid payment callback")
    if not re.fullmatch(r"[A-Za-z0-9]{1,100}", params.get("vnp_TxnRef", "")):
        raise ValueError("Invalid payment reference")
    if not re.fullmatch(r"[0-9]{1,12}", params.get("vnp_Amount", "")):
        raise ValueError("Invalid payment amount")
    for key in ("vnp_ResponseCode", "vnp_TransactionStatus"):
        if not re.fullmatch(r"[0-9]{2}", params.get(key, "")):
            raise ValueError("Invalid payment result")
    return params


def vnd_amount(value: Decimal) -> int:
    if not value.is_finite() or value != value.to_integral_value() or not 0 < value <= 9_999_999_999:
        raise AppServiceError(422, "VNPAY_INVALID_AMOUNT", "Số tiền của đơn hàng không hợp lệ.")
    return int(value)


def payment_url(
    config: SandboxConfig, *, reference: str, amount_vnd: int,
    created_at: datetime, expires_at: datetime, client_ip: str, bank_code: str | None,
) -> str:
    if config.pay_url not in SANDBOX_PAYMENT_URLS:
        raise AppServiceError(503, "VNPAY_INVALID_ENDPOINT", "Địa chỉ thanh toán chưa được cho phép.")
    ipaddress.ip_address(client_ip)
    params = {
        "vnp_Version": "2.1.0", "vnp_Command": "pay", "vnp_TmnCode": config.tmn_code,
        "vnp_Amount": str(vnd_amount(Decimal(amount_vnd)) * 100), "vnp_CurrCode": "VND",
        "vnp_TxnRef": reference, "vnp_OrderInfo": f"Thanh toan don hang {reference}",
        "vnp_OrderType": "other", "vnp_Locale": "vn", "vnp_ReturnUrl": config.return_url,
        "vnp_IpAddr": client_ip,
        "vnp_CreateDate": created_at.astimezone(VIETNAM_TZ).strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": expires_at.astimezone(VIETNAM_TZ).strftime("%Y%m%d%H%M%S"),
    }
    if bank_code:
        params["vnp_BankCode"] = bank_code
    params["vnp_SecureHash"] = sign_parameters(params, config.hash_secret)
    return f"{config.pay_url}?{urlencode(sorted(params.items()))}"
