"""Official VNPAY PAY v2.1.0, QueryDr & Refund cryptographic protocol (no bundled secrets)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import ipaddress
import re
from typing import Iterable, Literal, Mapping
from urllib.parse import quote_plus, urlencode, urlsplit

from app.core.config import Settings
from app.core.errors import AppServiceError

VnpayEnvMode = Literal["sandbox", "live"]
VIETNAM_TZ = timezone(timedelta(hours=7))
ATTEMPT_LIFETIME = timedelta(minutes=15)
_UNSIGNED_KEYS = frozenset({"vnp_SecureHash", "vnp_SecureHashType"})
_SAFE_KEY_RE = re.compile(r"^vnp_[A-Za-z0-9_]{1,60}$")
_SAFE_HASH_RE = re.compile(r"^[0-9a-fA-F]{128}$")
_SAFE_TXN_REF_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


@dataclass(frozen=True)
class VnpayCommerceConfig:
    env_mode: VnpayEnvMode
    environment_db_label: str  # SANDBOX_TEST | LIVE_PRODUCTION
    tmn_code: str
    hash_secret: str = field(repr=False)
    pay_url: str
    api_url: str
    return_url: str


def _validate_secret(secret: str) -> bool:
    return 16 <= len(secret) <= 512 and all(33 <= ord(ch) <= 126 for ch in secret)


def _validate_tmn_code(tmn_code: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9]{8}", tmn_code))


def _validate_https_or_local_url(raw_url: str, *, require_https: bool) -> bool:
    try:
        parsed = urlsplit(raw_url)
    except ValueError:
        return False
    if parsed.username or parsed.password or parsed.fragment:
        return False
    if require_https:
        return parsed.scheme == "https" and bool(parsed.hostname)
    return (
        parsed.scheme == "https"
        or (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"})
    ) and bool(parsed.hostname)


def get_vnpay_configuration_status(settings: Settings) -> dict[str, object]:
    """Return non-secret readiness status strictly separating sandbox and live."""
    sandbox_missing: list[str] = []
    if not _validate_tmn_code(settings.vnpay_tmn_code):
        sandbox_missing.append("VNPAY_SANDBOX_TMN_CODE")
    if not _validate_secret(settings.vnpay_hash_secret):
        sandbox_missing.append("VNPAY_SANDBOX_HASH_SECRET")
    if not _validate_https_or_local_url(settings.vnpay_return_url, require_https=False):
        sandbox_missing.append("VNPAY_SANDBOX_RETURN_URL")

    live_missing: list[str] = []
    if not _validate_tmn_code(settings.vnpay_prod_tmn_code):
        live_missing.append("VNPAY_PROD_TMN_CODE")
    if not _validate_secret(settings.vnpay_prod_hash_secret):
        live_missing.append("VNPAY_PROD_HASH_SECRET")
    if not _validate_https_or_local_url(settings.vnpay_prod_return_url, require_https=True):
        live_missing.append("VNPAY_PROD_RETURN_URL")

    return {
        "sandbox_enabled": bool(settings.vnpay_enabled),
        "sandbox_configured": bool(settings.vnpay_enabled and not sandbox_missing),
        "sandbox_missing_fields": sandbox_missing,
        "live_enabled": bool(settings.vnpay_live_enabled),
        "live_configured": bool(settings.vnpay_live_enabled and not live_missing),
        "live_missing_fields": live_missing,
    }


def resolve_vnpay_config(settings: Settings, env_mode: VnpayEnvMode = "sandbox") -> VnpayCommerceConfig:
    """Fail-closed resolver keeping sandbox and production merchant configs strictly isolated."""
    if env_mode == "live":
        if (
            not settings.vnpay_live_enabled
            or not _validate_tmn_code(settings.vnpay_prod_tmn_code)
            or not _validate_secret(settings.vnpay_prod_hash_secret)
            or not _validate_https_or_local_url(settings.vnpay_prod_return_url, require_https=True)
            or not _validate_https_or_local_url(settings.vnpay_prod_pay_url, require_https=True)
            or not _validate_https_or_local_url(settings.vnpay_prod_api_url, require_https=True)
        ):
            raise AppServiceError(
                503,
                "PAYMENT_PROVIDER_UNCONFIGURED",
                "Cổng thanh toán VNPAY môi trường thật chưa được cấu hình. Vui lòng liên hệ quản trị viên.",
            )
        return VnpayCommerceConfig(
            env_mode="live",
            environment_db_label="LIVE_PRODUCTION",
            tmn_code=settings.vnpay_prod_tmn_code,
            hash_secret=settings.vnpay_prod_hash_secret,
            pay_url=settings.vnpay_prod_pay_url,
            api_url=settings.vnpay_prod_api_url,
            return_url=settings.vnpay_prod_return_url,
        )

    if (
        not settings.vnpay_enabled
        or not _validate_tmn_code(settings.vnpay_tmn_code)
        or not _validate_secret(settings.vnpay_hash_secret)
        or not _validate_https_or_local_url(settings.vnpay_return_url, require_https=False)
        or not _validate_https_or_local_url(settings.vnpay_pay_url, require_https=False)
        or not _validate_https_or_local_url(settings.vnpay_api_url, require_https=False)
    ):
        raise AppServiceError(
            503,
            "PAYMENT_PROVIDER_UNCONFIGURED",
            "Cổng thanh toán trực tuyến VNPAY hiện chưa được cấu hình thông tin merchant.",
        )
    return VnpayCommerceConfig(
        env_mode="sandbox",
        environment_db_label="SANDBOX_TEST",
        tmn_code=settings.vnpay_tmn_code,
        hash_secret=settings.vnpay_hash_secret,
        pay_url=settings.vnpay_pay_url,
        api_url=settings.vnpay_api_url,
        return_url=settings.vnpay_return_url,
    )


def format_vnpay_timestamp(dt: datetime) -> str:
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(VIETNAM_TZ).strftime("%Y%m%d%H%M%S")


def compute_hmac_sha512(data: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), data.encode("utf-8"), hashlib.sha512).hexdigest()


def sign_pay_parameters(params: Mapping[str, str], secret: str) -> str:
    """Official VNPAY v2.1.0 PAY signing: sorted keys, quote_plus key=value joined by '&'."""
    canonical = "&".join(
        f"{quote_plus(str(k))}={quote_plus(str(v))}"
        for k, v in sorted(params.items())
        if k not in _UNSIGNED_KEYS and str(v) != ""
    )
    return compute_hmac_sha512(canonical, secret)


def build_vnpay_payment_url(
    config: VnpayCommerceConfig,
    *,
    vnp_txn_ref: str,
    amount_vnd: Decimal,
    created_at: datetime,
    expires_at: datetime,
    client_ip: str,
    order_info: str,
    bank_code: str | None = None,
) -> tuple[str, str, str]:
    """Return (signed_payment_url, vnp_create_date, vnp_expire_date) with exact Decimal*100 integer amount."""
    if not _SAFE_TXN_REF_RE.fullmatch(vnp_txn_ref):
        raise AppServiceError(422, "VNPAY_INVALID_REF", "Mã tham chiếu thanh toán không hợp lệ.")
    if not amount_vnd.is_finite() or amount_vnd != amount_vnd.to_integral_value() or amount_vnd <= 0:
        raise AppServiceError(422, "VNPAY_INVALID_AMOUNT", "Số tiền thanh toán VND không hợp lệ.")
    amount_x100 = int(amount_vnd) * 100
    if amount_x100 > 999_999_999_999:
        raise AppServiceError(422, "VNPAY_INVALID_AMOUNT", "Số tiền vượt ngưỡng hỗ trợ.")
    try:
        norm_ip = str(ipaddress.ip_address(client_ip))
    except ValueError:
        norm_ip = "127.0.0.1"

    create_str = format_vnpay_timestamp(created_at)
    expire_str = format_vnpay_timestamp(expires_at)
    safe_info = re.sub(r"[^A-Za-z0-9 :._-]", " ", order_info).strip()[:240] or f"Thanh toan {vnp_txn_ref}"
    params: dict[str, str] = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": config.tmn_code,
        "vnp_Amount": str(amount_x100),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": vnp_txn_ref,
        "vnp_OrderInfo": safe_info,
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": config.return_url,
        "vnp_IpAddr": norm_ip,
        "vnp_CreateDate": create_str,
        "vnp_ExpireDate": expire_str,
    }
    if bank_code and re.fullmatch(r"[A-Za-z0-9_]{2,20}", bank_code):
        params["vnp_BankCode"] = bank_code
    params["vnp_SecureHash"] = sign_pay_parameters(params, config.hash_secret)
    full_url = f"{config.pay_url}?{urlencode(sorted(params.items()))}"
    return full_url, create_str, expire_str


def verify_vnpay_callback_params(
    pairs: Iterable[tuple[str, str]],
    config: VnpayCommerceConfig,
) -> tuple[dict[str, str], bool, str | None]:
    """Parse and constant-time verify VNPAY GET IPN/Return parameters.

    Returns (params, signature_valid, reason_code). Never raises secret values.
    """
    params: dict[str, str] = {}
    total_size = 0
    for key, value in pairs:
        total_size += len(key.encode("utf-8")) + len(value.encode("utf-8"))
        if key in params or len(params) >= 40 or total_size > 8192:
            return {}, False, "MALFORMED_QUERY"
        if not _SAFE_KEY_RE.fullmatch(key):
            continue
        if any(ord(c) < 32 for c in value):
            return {}, False, "CONTROL_CHAR"
        params[key] = value

    supplied_hash = params.get("vnp_SecureHash", "")
    if not _SAFE_HASH_RE.fullmatch(supplied_hash):
        return params, False, "INVALID_SIGNATURE_FORMAT"
    expected_hash = sign_pay_parameters(params, config.hash_secret)
    if not hmac.compare_digest(expected_hash.lower(), supplied_hash.lower()):
        return params, False, "SIGNATURE_MISMATCH"
    if params.get("vnp_TmnCode") != config.tmn_code:
        return params, False, "MERCHANT_MISMATCH"
    if not _SAFE_TXN_REF_RE.fullmatch(params.get("vnp_TxnRef", "")):
        return params, False, "INVALID_TXN_REF"
    if params.get("vnp_CurrCode") and params.get("vnp_CurrCode") != "VND":
        return params, False, "CURRENCY_MISMATCH"
    if not re.fullmatch(r"[0-9]{1,12}", params.get("vnp_Amount", "")):
        return params, False, "INVALID_AMOUNT_FORMAT"
    if "vnp_ResponseCode" not in params or not re.fullmatch(r"[0-9]{2}", params.get("vnp_ResponseCode", "")):
        return params, False, "INVALID_RESPONSE_CODE"
    if "vnp_TransactionStatus" not in params or not re.fullmatch(r"[0-9]{2}", params.get("vnp_TransactionStatus", "")):
        return params, False, "INVALID_TRANSACTION_STATUS"
    return params, True, None


def build_querydr_payload(
    config: VnpayCommerceConfig,
    *,
    request_id: str,
    vnp_txn_ref: str,
    vnp_transaction_date: str,
    create_date: datetime,
    server_ip: str = "127.0.0.1",
    order_info: str = "Truy van trang thai giao dich",
    vnp_transaction_no: str | None = None,
) -> dict[str, str]:
    """Build official VNPAY QueryDr v2.1.0 request signed over the 9 pipe-delimited fields."""
    create_str = format_vnpay_timestamp(create_date)
    safe_info = re.sub(r"[|\r\n]", " ", order_info).strip()[:240]
    data = "|".join(
        [
            request_id,
            "2.1.0",
            "querydr",
            config.tmn_code,
            vnp_txn_ref,
            vnp_transaction_date,
            create_str,
            server_ip,
            safe_info,
        ]
    )
    payload: dict[str, str] = {
        "vnp_RequestId": request_id,
        "vnp_Version": "2.1.0",
        "vnp_Command": "querydr",
        "vnp_TmnCode": config.tmn_code,
        "vnp_TxnRef": vnp_txn_ref,
        "vnp_OrderInfo": safe_info,
        "vnp_TransactionDate": vnp_transaction_date,
        "vnp_CreateDate": create_str,
        "vnp_IpAddr": server_ip,
        "vnp_SecureHash": compute_hmac_sha512(data, config.hash_secret),
    }
    if vnp_transaction_no:
        payload["vnp_TransactionNo"] = vnp_transaction_no
    return payload


def verify_querydr_response(
    resp: Mapping[str, object],
    config: VnpayCommerceConfig,
    *,
    expected_txn_ref: str | None = None,
) -> bool:
    """Verify official VNPAY QueryDr v2.1.0 response over the 15 pipe-delimited fields."""
    supplied = str(resp.get("vnp_SecureHash") or "")
    if not _SAFE_HASH_RE.fullmatch(supplied):
        return False
    fields = (
        "vnp_ResponseId",
        "vnp_Command",
        "vnp_ResponseCode",
        "vnp_Message",
        "vnp_TmnCode",
        "vnp_TxnRef",
        "vnp_Amount",
        "vnp_BankCode",
        "vnp_PayDate",
        "vnp_TransactionNo",
        "vnp_TransactionType",
        "vnp_TransactionStatus",
        "vnp_OrderInfo",
        "vnp_PromotionCode",
        "vnp_PromotionAmount",
    )
    data = "|".join("" if resp.get(k) is None else str(resp.get(k)) for k in fields)
    expected = compute_hmac_sha512(data, config.hash_secret)
    if not hmac.compare_digest(expected.lower(), supplied.lower()):
        return False
    if str(resp.get("vnp_TmnCode") or "") != config.tmn_code:
        return False
    if str(resp.get("vnp_Command") or "") != "querydr":
        return False
    if expected_txn_ref and str(resp.get("vnp_TxnRef") or "") != expected_txn_ref:
        return False
    return True


def build_refund_payload(
    config: VnpayCommerceConfig,
    *,
    request_id: str,
    transaction_type: Literal["02", "03"],  # 02 = FULL, 03 = PARTIAL
    vnp_txn_ref: str,
    amount_vnd: Decimal,
    vnp_transaction_date: str,
    created_by: str,
    create_date: datetime,
    order_info: str,
    vnp_transaction_no: str = "",
    server_ip: str = "127.0.0.1",
) -> dict[str, str]:
    """Build official VNPAY Refund v2.1.0 request signed over the 13 pipe-delimited fields."""
    amount_x100 = str(int(amount_vnd) * 100)
    create_str = format_vnpay_timestamp(create_date)
    safe_by = re.sub(r"[|\r\n]", " ", created_by).strip()[:120] or "system"
    safe_info = re.sub(r"[|\r\n]", " ", order_info).strip()[:240] or f"Hoan tien {vnp_txn_ref}"
    data = "|".join(
        [
            request_id,
            "2.1.0",
            "refund",
            config.tmn_code,
            transaction_type,
            vnp_txn_ref,
            amount_x100,
            vnp_transaction_no,
            vnp_transaction_date,
            safe_by,
            create_str,
            server_ip,
            safe_info,
        ]
    )
    return {
        "vnp_RequestId": request_id,
        "vnp_Version": "2.1.0",
        "vnp_Command": "refund",
        "vnp_TmnCode": config.tmn_code,
        "vnp_TransactionType": transaction_type,
        "vnp_TxnRef": vnp_txn_ref,
        "vnp_Amount": amount_x100,
        "vnp_OrderInfo": safe_info,
        "vnp_TransactionNo": vnp_transaction_no,
        "vnp_TransactionDate": vnp_transaction_date,
        "vnp_CreateBy": safe_by,
        "vnp_CreateDate": create_str,
        "vnp_IpAddr": server_ip,
        "vnp_SecureHash": compute_hmac_sha512(data, config.hash_secret),
    }


def verify_refund_response(
    resp: Mapping[str, object],
    config: VnpayCommerceConfig,
    *,
    expected_txn_ref: str | None = None,
) -> bool:
    """Verify official VNPAY Refund v2.1.0 response over the 13 pipe-delimited fields."""
    supplied = str(resp.get("vnp_SecureHash") or "")
    if not _SAFE_HASH_RE.fullmatch(supplied):
        return False
    fields = (
        "vnp_ResponseId",
        "vnp_Command",
        "vnp_ResponseCode",
        "vnp_Message",
        "vnp_TmnCode",
        "vnp_TxnRef",
        "vnp_Amount",
        "vnp_BankCode",
        "vnp_PayDate",
        "vnp_TransactionNo",
        "vnp_TransactionType",
        "vnp_TransactionStatus",
        "vnp_OrderInfo",
    )
    data = "|".join("" if resp.get(k) is None else str(resp.get(k)) for k in fields)
    expected = compute_hmac_sha512(data, config.hash_secret)
    if not hmac.compare_digest(expected.lower(), supplied.lower()):
        return False
    if str(resp.get("vnp_TmnCode") or "") != config.tmn_code:
        return False
    if str(resp.get("vnp_Command") or "") != "refund":
        return False
    if expected_txn_ref and str(resp.get("vnp_TxnRef") or "") != expected_txn_ref:
        return False
    return True
